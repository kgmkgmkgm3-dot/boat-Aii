import copy
import datetime
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boat_ai

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

JST = datetime.timezone(datetime.timedelta(hours=9))
HISTORY_FILE = "race_history.json"
RANKING_FILE = "venue_ranking.json"
WEIGHTS_FILE = boat_ai.WEIGHTS_FILE

# 全場・全レース対応の設定（上限リミッター解除＆履歴拡大）
MAX_HISTORY = 1500       # 直近1,500R（約10日分の全場データ）を保持
MAX_PLACES_PER_RUN = 24  # 開催している全24場までまるごと巡回
MIN_TRAIN_RACES = 25     # 抜き打ち検証つき学習を始める最低レース数
MAX_WORKERS = 5          # 爆速＆安定の5並列
MAX_RUN_SECONDS = 360    # 最大6分で必ず切り上げて保存（無限待ち防止）


def _serialize_record(key: str, raw_rec: dict) -> dict:
    """raw_record のタプルキーを JSON 保存可能な形式に変換"""
    odds_ser = {
        f"{c[0]}-{c[1]}-{c[2]}": v
        for c, v in (raw_rec.get("odds_map") or {}).items()
    }
    tri_ser = [
        [list(c), int(p)]
        for c, p in (raw_rec.get("trifecta") or [])
    ]
    return {
        "key": key,
        "race": raw_rec.get("race"),
        "data": raw_rec.get("data"),
        "odds_map": odds_ser,
        "trifecta": tri_ser,
    }


def _deserialize_record(item: dict) -> dict:
    """JSON から読み込んだ履歴を boat_ai の学習関数用フォーマットへ復元"""
    odds_map = {}
    for k, v in (item.get("odds_map") or {}).items():
        if isinstance(k, str) and "-" in k:
            parts = k.split("-")
            if len(parts) == 3:
                odds_map[(int(parts[0]), int(parts[1]), int(parts[2]))] = float(v)
    trifecta = []
    for entry in (item.get("trifecta") or []):
        if isinstance(entry, (list, tuple)) and len(entry) == 2:
            c, p = entry
            if isinstance(c, (list, tuple)) and len(c) == 3:
                trifecta.append(((int(c[0]), int(c[1]), int(c[2])), int(p)))
    return {
        "key": item.get("key", ""),
        "race": item.get("race"),
        "data": item.get("data"),
        "odds_map": odds_map,
        "trifecta": trifecta,
    }


def load_history(filepath: str = HISTORY_FILE) -> list:
    if not os.path.exists(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, list):
            return raw
    except Exception as e:
        print(f"⚠️ 履歴読込エラー（新規作成します）: {e}")
    return []


def save_history(history: list, filepath: str = HISTORY_FILE) -> None:
    trimmed = history[-MAX_HISTORY:]
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, ensure_ascii=False)


def fetch_active_places(date_str: str) -> list:
    """指定日に開催中の全レース場名を取得（中止・順延の会場は自動除外）"""
    if hasattr(boat_ai, "fetch_active_places_safe"):
        info = boat_ai.fetch_active_places_safe(date_str)
        if info.get("canceled"):
            print(f"🛡️ 中止・順延を自動除外 ({date_str}): {'・'.join(info['canceled'])}")
        return info.get("active", [])
    code_to_place = {code: name for name, code in boat_ai.PLACES.items()}
    url = f"https://boatrace.jp/owpc/pc/race/index?hd={date_str}"
    found = []
    try:
        soup = boat_ai.fetch_soup(url, retries=2, timeout=(10, 25))
        for a in soup.select('a[href*="jcd="]'):
            href = a.get("href", "")
            m = re.search(r"jcd=(\d{2})", href)
            if m:
                name = code_to_place.get(m.group(1))
                if name and name not in found:
                    found.append(name)
    except Exception as e:
        print(f"⚠️ 開催場一覧の取得エラー ({date_str}): {e}")
    return found


def _collect_venue_races(date_str: str, place: str, existing_keys: set, weights: dict, deadline_ts: float = 0.0) -> list:
    """1会場ぶん（1R〜12R）の終了済みレースを回収"""
    jcd = boat_ai.PLACES[place]
    collected = []
    unfinished_streak = 0

    for rno in range(1, 13):
        if deadline_ts and time.time() >= deadline_ts:
            break
        key = f"{date_str}_{jcd}_{rno}"
        if key in existing_keys:
            unfinished_streak = 0
            continue

        try:
            ev = boat_ai.evaluate_race(date_str, jcd, place, rno, bet_unit=100, weights=weights)
            if ev.get("finished"):
                unfinished_streak = 0
                raw_rec = ev.get("raw_record") or {}
                if raw_rec.get("odds_map") and raw_rec.get("trifecta"):
                    collected.append(_serialize_record(key, raw_rec))
            else:
                unfinished_streak += 1
                if unfinished_streak >= 2:
                    break
        except Exception as e:
            print(f"  ⚠️ {place} {rno}R スキップ: {e}")

        time.sleep(0.15)

    return collected


def train_with_validation(history_raw: list, current_weights: dict) -> tuple:
    """古い8割で学習 → 直近2割で抜き打ち検証し、本当に改善したときだけ採用"""
    records = [_deserialize_record(item) for item in history_raw]
    records = [r for r in records if r.get("data") and r.get("odds_map") and r.get("trifecta")]
    total = len(records)

    if total < MIN_TRAIN_RACES:
        print(f"⏳ 履歴 {total}R（最低 {MIN_TRAIN_RACES}R 到達後に本番学習を開始します）")
        return False, current_weights

    val_size = max(6, int(total * 0.2))
    train_recs = records[:-val_size]
    val_recs = records[-val_size:]

    base_w = boat_ai.sanitize_weights(current_weights)
    before_val = boat_ai._evaluate_weights_on_records(val_recs, base_w)

    res = boat_ai.train_weights_from_races(train_recs, base_w)
    cand_w = res["new_weights"]
    after_val = boat_ai._evaluate_weights_on_records(val_recs, cand_w)

    now_str = datetime.datetime.now(JST).strftime("%Y/%m/%d %H:%M")
    gain = after_val["objective"] - before_val["objective"]

    print(
        f"🧪 抜き打ち検証 ({val_size}R): "
        f"スコア {before_val['objective']:.4f} → {after_val['objective']:.4f} ({gain:+.4f}) | "
        f"お宝ROI {before_val['ev_roi']:.1f}% → {after_val['ev_roi']:.1f}% | "
        f"的中6点ROI {before_val['top_roi']:.1f}% → {after_val['top_roi']:.1f}%"
    )

    if gain > 0.002:
        cand_w["trained_races"] = max(base_w.get("trained_races", 0), total)
        cand_w["last_updated"] = now_str
        print("🎉 検証クリア！新しい脳みそを採用しました。")
        for ch in res.get("changes", []):
            print(f"   - {ch}")
        return True, cand_w

    kept_w = copy.deepcopy(base_w)
    kept_w["trained_races"] = max(base_w.get("trained_races", 0), total)
    kept_w["last_updated"] = now_str
    print("🛡️ 現行の脳みそが優秀なため重みは維持し、学習レース数のみ更新しました。")
    return True, kept_w



def build_venue_ranking(history_raw: list, weights: dict, bet_unit: int = 100) -> dict:
    """全履歴から日付別＆累計の会場別成績ランキング（的中数・的中率・回収率）を集計"""
    w = boat_ai.sanitize_weights(weights)
    code_to_place = {code: name for name, code in boat_ai.PLACES.items()}

    def _new_bucket(place_name: str) -> dict:
        return {
            "place": place_name, "races": 0,
            "top_hits": 0, "top_cost": 0, "top_return": 0,
            "ev_bet_races": 0, "ev_hits": 0, "ev_cost": 0, "ev_return": 0,
        }

    def _finalize(bucket_map: dict) -> list:
        out = []
        for b in bucket_map.values():
            races = b["races"]
            if races <= 0:
                continue
            top_hr = round(b["top_hits"] / races * 100.0, 1)
            top_roi = round(b["top_return"] / b["top_cost"] * 100.0, 1) if b["top_cost"] > 0 else 0.0
            ev_hr = round(b["ev_hits"] / b["ev_bet_races"] * 100.0, 1) if b["ev_bet_races"] > 0 else 0.0
            ev_roi = round(b["ev_return"] / b["ev_cost"] * 100.0, 1) if b["ev_cost"] > 0 else 0.0
            out.append({
                "place": b["place"],
                "races": races,
                "top_hits": b["top_hits"],
                "top_hit_rate": top_hr,
                "top_cost": b["top_cost"],
                "top_return": b["top_return"],
                "top_roi": top_roi,
                "ev_bet_races": b["ev_bet_races"],
                "ev_hits": b["ev_hits"],
                "ev_hit_rate": ev_hr,
                "ev_cost": b["ev_cost"],
                "ev_return": b["ev_return"],
                "ev_roi": ev_roi,
            })
        out.sort(key=lambda x: (x["top_hits"], x["top_hit_rate"], x["top_roi"]), reverse=True)
        return out

    by_date_buckets = {}
    cum_buckets = {}

    for item in history_raw:
        rec = _deserialize_record(item)
        data = rec.get("data")
        odds_map = rec.get("odds_map") or {}
        tri = rec.get("trifecta") or []
        if not data or not odds_map or not tri:
            continue

        key = rec.get("key", "")
        parts = key.split("_")
        date_str = parts[0] if len(parts) >= 1 and len(parts[0]) == 8 else str(data.get("date", ""))
        place = data.get("place") or (code_to_place.get(parts[1]) if len(parts) >= 2 else "")
        if not date_str or not place:
            continue

        winning_map = dict(tri)
        _, trifecta_probs, _ = boat_ai.score_boats(data, [], weights=w)
        dist = boat_ai.analyze_market_distortion(trifecta_probs, odds_map)

        top_bets = [c for c, _ in sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]]
        top_cost = len(top_bets) * bet_unit
        top_ret = sum(winning_map[c] * bet_unit // 100 for c in top_bets if c in winning_map)
        top_hit = 1 if top_ret > 0 else 0

        ev_bets = [c for c, _, _, _ in dist["ev_picks"][:4]]
        ev_cost = len(ev_bets) * bet_unit
        ev_ret = sum(winning_map[c] * bet_unit // 100 for c in ev_bets if c in winning_map)
        ev_hit = 1 if ev_ret > 0 else 0

        d_map = by_date_buckets.setdefault(date_str, {})
        for target_map in (d_map, cum_buckets):
            bk = target_map.setdefault(place, _new_bucket(place))
            bk["races"] += 1
            bk["top_hits"] += top_hit
            bk["top_cost"] += top_cost
            bk["top_return"] += top_ret
            if ev_bets:
                bk["ev_bet_races"] += 1
                bk["ev_hits"] += ev_hit
                bk["ev_cost"] += ev_cost
                bk["ev_return"] += ev_ret

    sorted_dates = sorted(by_date_buckets.keys(), reverse=True)[:14]
    by_date_out = {d: _finalize(by_date_buckets[d]) for d in sorted_dates}
    now_str = datetime.datetime.now(JST).strftime("%Y/%m/%d %H:%M")

    return {
        "updated_at": now_str,
        "latest_date": sorted_dates[0] if sorted_dates else "",
        "dates": sorted_dates,
        "by_date": by_date_out,
        "cumulative": _finalize(cum_buckets),
        "total_races": sum(b["races"] for b in cum_buckets.values()),
    }


def save_venue_ranking(ranking: dict, filepath: str = RANKING_FILE) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(ranking, f, ensure_ascii=False, indent=2)


def main():
    t0 = time.time()
    now_jst = datetime.datetime.now(JST)
    today_str = now_jst.strftime("%Y%m%d")
    yesterday_str = (now_jst - datetime.timedelta(days=1)).strftime("%Y%m%d")

    print(f"🤖 BOAT AI 全場自動学習ロボット起動 ({now_jst.strftime('%Y/%m/%d %H:%M')} JST)")

    weights = boat_ai.load_weights(WEIGHTS_FILE)
    history = load_history(HISTORY_FILE)
    existing_keys = {item.get("key", "") for item in history if item.get("key")}
    print(f"📚 既存履歴: {len(history)}R / 現在の累計学習: {weights.get('trained_races', 0)}R")

    new_records = []
    places_done = 0

    deadline_ts = t0 + MAX_RUN_SECONDS

    for target_date in (today_str, yesterday_str):
        if places_done >= MAX_PLACES_PER_RUN or time.time() >= deadline_ts:
            break

        active_places = fetch_active_places(target_date)
        print(f"📅 {target_date}: {len(active_places)}場開催 ({'・'.join(active_places)})")
        if not active_places:
            continue

        # まだ未回収レースが残っている場だけを対象にする
        todo_places = []
        for p in active_places:
            jcd = boat_ai.PLACES[p]
            already_cnt = sum(1 for r in range(1, 13) if f"{target_date}_{jcd}_{r}" in existing_keys)
            if already_cnt < 12:
                todo_places.append(p)

        remaining_slots = MAX_PLACES_PER_RUN - places_done
        batch_places = todo_places[:remaining_slots]
        if not batch_places:
            continue

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            fut_map = {
                ex.submit(_collect_venue_races, target_date, p, existing_keys, weights, deadline_ts): p
                for p in batch_places
            }
            for fut in as_completed(fut_map):
                p = fut_map[fut]
                try:
                    got = fut.result()
                    if got:
                        new_records.extend(got)
                        for rec in got:
                            existing_keys.add(rec["key"])
                        places_done += 1
                        print(f"  ✅ {target_date} {p}: +{len(got)}R 回収")
                except Exception as e:
                    print(f"  ⚠️ {target_date} {p} 失敗: {e}")

        # 今日分で十分回収できたら昨日分はスキップ（取りこぼしがあれば昨日も補完）
        if target_date == today_str and len(new_records) >= 12 and places_done >= len(active_places):
            break

    if new_records:
        history.extend(new_records)
        save_history(history, HISTORY_FILE)
        print(f"💾 新規 {len(new_records)}R を保存（累計履歴: {min(len(history), MAX_HISTORY)}R）")
    else:
        print("ℹ️ 新規の終了済みレースはありませんでした。")

    updated, new_weights = train_with_validation(history, weights)
    if updated or (not os.path.exists(WEIGHTS_FILE) and len(history) >= MIN_TRAIN_RACES):
        boat_ai.save_weights(new_weights, WEIGHTS_FILE)
        print(f"🧠 {WEIGHTS_FILE} を保存しました（累計 {new_weights.get('trained_races', 0)}R）")

    if history:
        try:
            ranking_weights = new_weights if updated else weights
            ranking = build_venue_ranking(history, ranking_weights)
            save_venue_ranking(ranking, RANKING_FILE)
            latest_d = ranking.get("latest_date", "-")
            top_v = (ranking.get("by_date", {}).get(latest_d) or [{}])[0]
            top_txt = f"{top_v.get('place', '-')} {top_v.get('top_hits', 0)}/{top_v.get('races', 0)}R" if top_v else "-"
            print(f"🏆 会場別ランキング保存完了 ({RANKING_FILE}) / 最新日({latest_d}) 1位: {top_txt}")
        except Exception as e:
            print(f"⚠️ 会場別ランキング生成エラー: {e}")

    elapsed = round(time.time() - t0, 1)
    print(f"🏁 完了！（所要時間: {elapsed}秒）")


if __name__ == "__main__":
    main()
