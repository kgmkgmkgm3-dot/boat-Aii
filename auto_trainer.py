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


def build_selection_profile(history_raw: list, weights: dict, bet_unit: int = 100) -> dict:
    """
    135%版：全履歴から『今日の厳選TOP10』『各会場最大5R選別』の精度を毎日自動更新する
    selection_profile.json (v2) を学習生成する。
    ・会場別の6点的中率 / 非ガミり的中率（払戻>=600円） / 6点回収率 / 2コース差し勝率
    ・前半（1〜6R）vs 後半（7〜12R）の会場別得意ゾーン学習
    ・1番人気オッズ帯別（<7倍 / 7〜12倍 / 12倍以上）の回収率＆補正学習
    ・直近7日間の決まり手トレンド（イン・2差し・まくり）学習
    ・パターン別（A1イン・2コース実力差し・機力差・ガミり地雷・F多発）の実績補正
    """
    w = boat_ai.sanitize_weights(weights)
    code_to_place = {code: name for name, code in boat_ai.PLACES.items()}
    profile = copy.deepcopy(boat_ai.DEFAULT_SELECTION_PROFILE)

    def _parse_date_ymd(d_str: str):
        if len(d_str) == 8 and d_str.isdigit():
            try:
                return datetime.date(int(d_str[:4]), int(d_str[4:6]), int(d_str[6:8]))
            except Exception:
                return None
        return None

    # 直近7日間の基準日（履歴内の最新開催日）を特定
    all_dates = []
    for item in history_raw:
        k_s = str(item.get("key", ""))
        p0 = k_s.split("_")[0] if "_" in k_s else ""
        d_obj = _parse_date_ymd(p0) or _parse_date_ymd(str((item.get("data") or {}).get("date", "")))
        if d_obj is not None:
            all_dates.append(d_obj)
    latest_date = max(all_dates) if all_dates else None
    recent_cutoff = (latest_date - datetime.timedelta(days=6)) if latest_date else None

    venue_stats = {}
    pat_stats = {
        "in_a1": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "sashi2": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "motor_gap": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "torigami": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "f_risk": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
    }
    fav_band_stats = {
        "low": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "mid": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
        "high": {"n": 0, "hit": 0, "non_tg": 0, "cost": 0, "ret": 0},
    }
    r7_global = {"races": 0, "in_wins": 0, "sashi2_wins": 0, "makuri_wins": 0}
    r7_venues = {}

    tot_races = tot_hits = tot_non_tg = tot_cost = tot_ret = 0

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
        if not place:
            continue

        race_no = rec.get("race") or data.get("race")
        if race_no is None and len(parts) >= 3 and parts[2].isdigit():
            race_no = int(parts[2])
        try:
            race_no = int(race_no or 1)
        except Exception:
            race_no = 1

        winning_map = dict(tri)
        win_first_boats = {c[0] for c in winning_map.keys()}

        ranked, trifecta_probs, _ = boat_ai.score_boats(data, [], weights=w)
        top6 = boat_ai.build_smart_top6(data, ranked, trifecta_probs, odds_map)
        if not top6:
            continue

        cost = len(top6) * bet_unit
        ret = sum(winning_map[c] * bet_unit // 100 for c in top6 if c in winning_map)
        is_hit = 1 if ret > 0 else 0
        is_non_tg = 1 if ret >= cost else 0

        tot_races += 1
        tot_hits += is_hit
        tot_non_tg += is_non_tg
        tot_cost += cost
        tot_ret += ret

        boats = data.get("boats", [])
        course_to_boat = {(b.get("st_course") or b["boat"]): b for b in boats}
        c1 = course_to_boat.get(1)
        c2 = course_to_boat.get(2)
        c3 = course_to_boat.get(3)
        c4 = course_to_boat.get(4)
        in_win = 1 if (c1 and c1["boat"] in win_first_boats) else 0
        sashi2_win = 1 if (c2 and c2["boat"] in win_first_boats) else 0
        makuri_win = 1 if (
            (c3 and c3["boat"] in win_first_boats) or (c4 and c4["boat"] in win_first_boats)
        ) else 0

        vs = venue_stats.setdefault(place, {
            "races": 0, "hits": 0, "non_tg": 0, "cost": 0, "ret": 0,
            "in_wins": 0, "sashi2_wins": 0,
            "h1_n": 0, "h1_non_tg": 0, "h1_cost": 0, "h1_ret": 0,
            "h2_n": 0, "h2_non_tg": 0, "h2_cost": 0, "h2_ret": 0,
        })
        vs["races"] += 1
        vs["hits"] += is_hit
        vs["non_tg"] += is_non_tg
        vs["cost"] += cost
        vs["ret"] += ret
        vs["in_wins"] += in_win
        vs["sashi2_wins"] += sashi2_win

        if race_no <= 6:
            vs["h1_n"] += 1
            vs["h1_non_tg"] += is_non_tg
            vs["h1_cost"] += cost
            vs["h1_ret"] += ret
        else:
            vs["h2_n"] += 1
            vs["h2_non_tg"] += is_non_tg
            vs["h2_cost"] += cost
            vs["h2_ret"] += ret

        # 1番人気オッズ帯ごとの成績集計
        valid_odds = [o for o in odds_map.values() if o and o > 0]
        if valid_odds:
            fav1 = min(valid_odds)
            b_key = "low" if fav1 < 7.0 else ("mid" if fav1 < 12.0 else "high")
            fb = fav_band_stats[b_key]
            fb["n"] += 1
            fb["hit"] += is_hit
            fb["non_tg"] += is_non_tg
            fb["cost"] += cost
            fb["ret"] += ret

        # 直近7日間の決まり手トレンド集計
        d_obj = _parse_date_ymd(date_str)
        if recent_cutoff is not None and d_obj is not None and d_obj >= recent_cutoff:
            r7_global["races"] += 1
            r7_global["in_wins"] += in_win
            r7_global["sashi2_wins"] += sashi2_win
            r7_global["makuri_wins"] += makuri_win

            rv = r7_venues.setdefault(place, {
                "races": 0, "non_tg": 0, "cost": 0, "ret": 0,
                "in_wins": 0, "sashi2_wins": 0, "makuri_wins": 0,
            })
            rv["races"] += 1
            rv["non_tg"] += is_non_tg
            rv["cost"] += cost
            rv["ret"] += ret
            rv["in_wins"] += in_win
            rv["sashi2_wins"] += sashi2_win
            rv["makuri_wins"] += makuri_win

        if c1 and c1.get("class") == "A1":
            p = pat_stats["in_a1"]
            p["n"] += 1; p["hit"] += is_hit; p["non_tg"] += is_non_tg; p["cost"] += cost; p["ret"] += ret

        c2_nat = boat_ai.parse_float(c2.get("nat_win"), 0.0) if c2 else 0.0
        c2_mot = boat_ai.parse_float(c2.get("motor_2ren"), 33.0) if c2 else 33.0
        if c2 and (c2.get("class") == "A1" or c2_nat >= 6.20 or c2_mot >= 40.0):
            p = pat_stats["sashi2"]
            p["n"] += 1; p["hit"] += is_hit; p["non_tg"] += is_non_tg; p["cost"] += cost; p["ret"] += ret

        mots = [boat_ai.parse_float(b.get("motor_2ren"), 33.0) or 33.0 for b in boats]
        if mots and (max(mots) - min(mots)) >= 14.0:
            p = pat_stats["motor_gap"]
            p["n"] += 1; p["hit"] += is_hit; p["non_tg"] += is_non_tg; p["cost"] += cost; p["ret"] += ret

        top6_odds = [odds_map[c] for c in top6 if c in odds_map and odds_map[c] and odds_map[c] > 0]
        if top6_odds and min(top6_odds) < 6.0 and (sum(top6_odds) / len(top6_odds)) < 8.5:
            p = pat_stats["torigami"]
            p["n"] += 1; p["hit"] += is_hit; p["non_tg"] += is_non_tg; p["cost"] += cost; p["ret"] += ret

        f_cnt = sum(1 for b in boats if "F1" in str(b.get("F", "")) or "F2" in str(b.get("F", "")))
        if f_cnt >= 3:
            p = pat_stats["f_risk"]
            p["n"] += 1; p["hit"] += is_hit; p["non_tg"] += is_non_tg; p["cost"] += cost; p["ret"] += ret

    now_str = datetime.datetime.now(JST).strftime("%Y/%m/%d %H:%M")
    profile["version"] = 2
    profile["updated_at"] = now_str
    profile["trained_races"] = tot_races

    if tot_races == 0:
        return profile

    g_hit = tot_hits / tot_races * 100.0
    g_non_tg = tot_non_tg / tot_races * 100.0
    g_roi = (tot_ret / tot_cost * 100.0) if tot_cost > 0 else 0.0
    profile["global_top6_hit_rate"] = round(g_hit, 1)
    profile["global_non_torigami_rate"] = round(g_non_tg, 1)
    profile["global_top6_roi"] = round(g_roi, 1)

    # 1番人気オッズ帯学習の確定
    for b_key, fb in fav_band_stats.items():
        bn = fb["n"]
        if bn <= 0:
            continue
        b_hr = fb["hit"] / bn * 100.0
        b_ntg = fb["non_tg"] / bn * 100.0
        b_roi = (fb["ret"] / fb["cost"] * 100.0) if fb["cost"] > 0 else 0.0
        shrink = min(1.0, bn / 20.0)
        raw_b = ((b_ntg - g_non_tg) * 0.25 + (b_roi - g_roi) * 0.10) * shrink
        b_bonus = round(max(-6.0, min(7.0, raw_b)), 2)
        profile["fav_odds_bands"][b_key].update({
            "races": bn,
            "hit_rate": round(b_hr, 1),
            "non_torigami_rate": round(b_ntg, 1),
            "roi": round(b_roi, 1),
            "bonus": b_bonus,
        })

    # 会場別 ＋ 前半(1-6R)/後半(7-12R)得意ゾーンの確定
    venues_out = {}
    for place, vs in venue_stats.items():
        n = vs["races"]
        if n <= 0:
            continue
        hr = vs["hits"] / n * 100.0
        ntg = vs["non_tg"] / n * 100.0
        roi = (vs["ret"] / vs["cost"] * 100.0) if vs["cost"] > 0 else 0.0
        in_r = vs["in_wins"] / n * 100.0
        s2_r = vs["sashi2_wins"] / n * 100.0

        shrink = min(1.0, n / 20.0)
        raw_bonus = ((ntg - g_non_tg) * 0.35 + (roi - g_roi) * 0.12) * shrink
        v_bonus = round(max(-8.0, min(10.0, raw_bonus)), 2)

        def _half_metrics(hn: int, h_ntg: int, h_cost: int, h_ret: int):
            if hn <= 0 or h_cost <= 0:
                return 0.0, 0.0
            h_roi = h_ret / h_cost * 100.0
            h_ntg_r = h_ntg / hn * 100.0
            h_shrink = min(1.0, hn / 12.0)
            h_raw = ((h_ntg_r - ntg) * 0.20 + (h_roi - roi) * 0.08) * h_shrink
            return round(h_roi, 1), round(max(-5.0, min(6.0, h_raw)), 2)

        h1_roi, h1_bonus = _half_metrics(vs["h1_n"], vs["h1_non_tg"], vs["h1_cost"], vs["h1_ret"])
        h2_roi, h2_bonus = _half_metrics(vs["h2_n"], vs["h2_non_tg"], vs["h2_cost"], vs["h2_ret"])

        venues_out[place] = {
            "races": n,
            "top6_hit_rate": round(hr, 1),
            "non_torigami_rate": round(ntg, 1),
            "top6_roi": round(roi, 1),
            "in_win_rate": round(in_r, 1),
            "sashi2_rate": round(s2_r, 1),
            "venue_bonus": v_bonus,
            "first_half_races": vs["h1_n"],
            "first_half_roi": h1_roi,
            "first_half_bonus": h1_bonus,
            "second_half_races": vs["h2_n"],
            "second_half_roi": h2_roi,
            "second_half_bonus": h2_bonus,
        }
    profile["venues"] = venues_out

    # 直近7日間の決まり手トレンド確定
    r7_n = r7_global["races"]
    r7_venues_out = {}
    if r7_n > 0:
        for place, rv in r7_venues.items():
            rn = rv["races"]
            if rn <= 0:
                continue
            r_in = rv["in_wins"] / rn * 100.0
            r_s2 = rv["sashi2_wins"] / rn * 100.0
            r_mk = rv["makuri_wins"] / rn * 100.0
            r_ntg = rv["non_tg"] / rn * 100.0
            r_roi = (rv["ret"] / rv["cost"] * 100.0) if rv["cost"] > 0 else 0.0
            r_shrink = min(1.0, rn / 10.0)
            r_raw = ((r_ntg - g_non_tg) * 0.22 + (r_roi - g_roi) * 0.08) * r_shrink
            r_bonus = round(max(-4.0, min(5.0, r_raw)), 2)

            tag = ""
            if rn >= 5:
                if r_in >= 62.0:
                    tag = "直近イン強"
                elif r_s2 >= 22.0:
                    tag = "直近2差し増"
                elif r_mk >= 28.0:
                    tag = "直近まくり増"

            r7_venues_out[place] = {
                "races": rn,
                "in_rate": round(r_in, 1),
                "sashi2_rate": round(r_s2, 1),
                "makuri_rate": round(r_mk, 1),
                "recent_roi": round(r_roi, 1),
                "recent_bonus": r_bonus,
                "trend_tag": tag,
            }

        profile["recent_7d"] = {
            "races": r7_n,
            "in_rate": round(r7_global["in_wins"] / r7_n * 100.0, 1),
            "sashi2_rate": round(r7_global["sashi2_wins"] / r7_n * 100.0, 1),
            "makuri_rate": round(r7_global["makuri_wins"] / r7_n * 100.0, 1),
            "venues": r7_venues_out,
        }

    pb = profile["pattern_bonuses"]

    def _adjust_bonus(key_stat: str, key_pb: str, base_val: float, lo: float, hi: float, invert: bool = False):
        ps = pat_stats[key_stat]
        if ps["n"] < 15 or ps["cost"] <= 0:
            return
        p_roi = ps["ret"] / ps["cost"] * 100.0
        p_ntg = ps["non_tg"] / ps["n"] * 100.0
        delta = (p_roi - g_roi) * 0.08 + (p_ntg - g_non_tg) * 0.15
        if invert:
            delta = -delta
        pb[key_pb] = round(max(lo, min(hi, base_val + delta)), 2)

    _adjust_bonus("in_a1", "in_a1_bonus", 8.0, 3.0, 14.0)
    _adjust_bonus("sashi2", "sashi2_bonus", 7.5, 3.0, 14.0)
    _adjust_bonus("motor_gap", "motor_gap_bonus", 6.0, 2.0, 11.0)
    _adjust_bonus("torigami", "torigami_penalty", 18.0, 10.0, 28.0, invert=True)
    _adjust_bonus("f_risk", "f_risk_penalty", 14.0, 8.0, 24.0, invert=True)

    return profile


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
        ranking_weights = new_weights if updated else weights
        try:
            ranking = build_venue_ranking(history, ranking_weights)
            save_venue_ranking(ranking, RANKING_FILE)
            latest_d = ranking.get("latest_date", "-")
            top_v = (ranking.get("by_date", {}).get(latest_d) or [{}])[0]
            top_txt = f"{top_v.get('place', '-')} {top_v.get('top_hits', 0)}/{top_v.get('races', 0)}R" if top_v else "-"
            print(f"🏆 会場別ランキング保存完了 ({RANKING_FILE}) / 最新日({latest_d}) 1位: {top_txt}")
        except Exception as e:
            print(f"⚠️ 会場別ランキング生成エラー: {e}")

        try:
            sel_prof = build_selection_profile(history, ranking_weights)
            boat_ai.save_selection_profile(sel_prof, boat_ai.SELECTION_PROFILE_FILE)
            print(
                f"🎯 厳選プロファイル更新完了 ({boat_ai.SELECTION_PROFILE_FILE}) / "
                f"累計{sel_prof.get('trained_races', 0)}R · 非ガミり的中率{sel_prof.get('global_non_torigami_rate', 0.0):.1f}% · "
                f"6点回収率{sel_prof.get('global_top6_roi', 0.0):.1f}%"
            )
        except Exception as e:
            print(f"⚠️ 厳選プロファイル生成エラー: {e}")

    elapsed = round(time.time() - t0, 1)
    print(f"🏁 完了！（所要時間: {elapsed}秒）")


if __name__ == "__main__":
    main()
