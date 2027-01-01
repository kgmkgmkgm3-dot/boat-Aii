import copy
import datetime
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boat_ai

JST = datetime.timezone(datetime.timedelta(hours=9))
HISTORY_FILE = "race_history.json"
WEIGHTS_FILE = boat_ai.WEIGHTS_FILE

# 全場・全レース対応の設定（上限リミッター解除＆履歴拡大）
MAX_HISTORY = 1500       # 直近1,500R（約10日分の全場データ）を保持
MAX_PLACES_PER_RUN = 24  # 開催している全24場までまるごと巡回
MIN_TRAIN_RACES = 25     # 抜き打ち検証つき学習を始める最低レース数
MAX_WORKERS = 2          # boatrace.jpに優しい安定2並列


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


def _collect_venue_races(date_str: str, place: str, existing_keys: set, weights: dict) -> list:
    """1会場ぶん（1R〜12R）の終了済みレースを回収"""
    jcd = boat_ai.PLACES[place]
    collected = []
    unfinished_streak = 0

    for rno in range(1, 13):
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

    for target_date in (today_str, yesterday_str):
        if places_done >= MAX_PLACES_PER_RUN:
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
                ex.submit(_collect_venue_races, target_date, p, existing_keys, weights): p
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

    elapsed = round(time.time() - t0, 1)
    print(f"🏁 完了！（所要時間: {elapsed}秒）")


if __name__ == "__main__":
    main()
