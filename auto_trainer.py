import copy
import datetime
import json
import os
import re
import time
import boat_ai

JST = datetime.timezone(datetime.timedelta(hours=9))
HISTORY_FILE = "race_history.json"
WEIGHTS_FILE = boat_ai.WEIGHTS_FILE

MAX_HISTORY = 300        # 貯金箱に保存する最大レース数
MAX_PLACES_PER_RUN = 4   # 1回の自動実行で巡回する最大場数（サイト負荷配慮）
MIN_TRAIN_RACES = 25     # テスト合格制の本番学習を始める最低レース数


def fetch_active_places(date_str: str) -> list:
    """指定日に開催中のレース場一覧を取得"""
    code_to_place = {code: name for name, code in boat_ai.PLACES.items()}
    url = f"https://boatrace.jp/owpc/pc/race/index?hd={date_str}"
    found = []
    try:
        soup = boat_ai.fetch_soup(url, retries=2)
        for a in soup.select('a[href*="jcd="]'):
            href = a.get("href", "")
            m = re.search(r"jcd=(\d{2})", href)
            if m:
                name = code_to_place.get(m.group(1))
                if name and name not in found:
                    found.append(name)
    except Exception as e:
        print(f"⚠️ 開催一覧取得エラー ({date_str}): {e}")
    return found


def serialize_record(raw_rec: dict, date_str: str, place: str) -> dict:
    """学習用レコードをJSON保存できる形に変換"""
    jcd = raw_rec["data"].get("jcd", boat_ai.PLACES.get(place, "00"))
    race_no = int(raw_rec["race"])
    race_id = f"{date_str}_{jcd}_{race_no:02d}"

    odds_str = {}
    for comb, odd in (raw_rec.get("odds_map") or {}).items():
        if odd and odd > 0:
            odds_str[f"{comb[0]}-{comb[1]}-{comb[2]}"] = float(odd)

    trifecta_ser = [[list(c), int(p)] for c, p in (raw_rec.get("trifecta") or [])]

    return {
        "id": race_id,
        "date": date_str,
        "place": place,
        "race": race_no,
        "data": raw_rec["data"],
        "odds_map": odds_str,
        "trifecta": trifecta_ser,
    }


def deserialize_record(item: dict) -> dict:
    """JSONから読み込んだレコードを計算用の形に戻す"""
    odds_map = {}
    for k, v in (item.get("odds_map") or {}).items():
        parts = k.split("-")
        if len(parts) == 3:
            odds_map[(int(parts[0]), int(parts[1]), int(parts[2]))] = float(v)

    trifecta = [(tuple(c), int(p)) for c, p in (item.get("trifecta") or [])]

    return {
        "race": int(item["race"]),
        "data": item["data"],
        "odds_map": odds_map,
        "trifecta": trifecta,
    }


def load_history() -> list:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception as e:
            print(f"⚠️ 履歴読み込みエラー（新規作成します）: {e}")
    return []


def save_history(items: list):
    trimmed = items[-MAX_HISTORY:]
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, ensure_ascii=False)
    print(f"💾 履歴保存完了: 合計 {len(trimmed)} レース ({HISTORY_FILE})")


def collect_finished_races(existing_ids: set, current_weights: dict) -> list:
    """今日（少なければ昨日も）の終了済みレースを最大4場ぶん回収"""
    now_jst = datetime.datetime.now(JST)
    target_dates = [
        now_jst.strftime("%Y%m%d"),
        (now_jst - datetime.timedelta(days=1)).strftime("%Y%m%d"),
    ]

    collected = []
    places_done = 0

    for date_str in target_dates:
        if places_done >= MAX_PLACES_PER_RUN:
            break

        places = fetch_active_places(date_str)
        print(f"📅 {date_str} の開催場: {len(places)}場 {places}")

        for place in places:
            if places_done >= MAX_PLACES_PER_RUN:
                break

            jcd = boat_ai.PLACES[place]
            place_added = 0
            unfinished_streak = 0

            for rno in range(1, 13):
                race_id = f"{date_str}_{jcd}_{rno:02d}"
                if race_id in existing_ids:
                    continue

                try:
                    ev = boat_ai.evaluate_race(
                        date_str, jcd, place, rno, bet_unit=100, weights=current_weights
                    )
                    if ev.get("finished") and ev.get("raw_record"):
                        rec = serialize_record(ev["raw_record"], date_str, place)
                        # オッズと結果の両方が揃った綺麗なデータだけ貯金する
                        if rec["odds_map"] and rec["trifecta"]:
                            collected.append(rec)
                            existing_ids.add(race_id)
                            place_added += 1
                        unfinished_streak = 0
                    else:
                        unfinished_streak += 1
                        if unfinished_streak >= 2:
                            break
                except Exception as e:
                    print(f"  ⚠️ {date_str} {place} {rno}R スキップ: {e}")

                time.sleep(0.5)

            if place_added > 0:
                places_done += 1
                print(f"  ✅ {date_str} {place}: 新規 {place_added}R 回収完了")

    return collected


def train_with_validation(history_items: list, current_weights: dict) -> dict:
    """過去8割で勉強 → 直近2割で抜き打ちテスト → 合格時のみ採用"""
    total = len(history_items)
    if total < MIN_TRAIN_RACES:
        print(f"⏳ データ貯金中 ({total}/{MIN_TRAIN_RACES}R)。暴走防止のため学習はまだ待機します。")
        return current_weights

    records = [deserialize_record(it) for it in history_items]

    # 古い8割で勉強し、直近の2割（最低6レース）を抜き打ちテストにする
    val_size = max(6, int(total * 0.20))
    train_records = records[:-val_size]
    val_records = records[-val_size:]

    print(f"🧠 自律学習スタート: 勉強用 {len(train_records)}R / 抜き打ちテスト用 {len(val_records)}R")

    result = boat_ai.train_weights_from_races(train_records, current_weights)
    cand_weights = copy.deepcopy(result["new_weights"])

    # 抜き打ちテストで実力をチェック
    base_val = boat_ai._evaluate_weights_on_records(val_records, current_weights)
    cand_val = boat_ai._evaluate_weights_on_records(val_records, cand_weights)

    print(
        f"📊 抜き打ちテスト結果:\n"
        f"   現在スコア: {base_val['objective']:.4f} "
        f"(お宝ROI {base_val['ev_roi']:.1f}% / 本線ROI {base_val['top_roi']:.1f}%)\n"
        f"   新案スコア: {cand_val['objective']:.4f} "
        f"(お宝ROI {cand_val['ev_roi']:.1f}% / 本線ROI {cand_val['top_roi']:.1f}%)"
    )

    if cand_val["objective"] > base_val["objective"] + 0.002:
        print("🎉 抜き打ちテスト合格！新しい脳みそを採用します。")
        for ch in result["changes"]:
            print(f"   🔧 {ch}")
        cand_weights["trained_races"] = total
        return cand_weights
    else:
        print("🛡️ テスト基準に届かず（過学習防止のため現在の脳みそを維持します）")
        kept = copy.deepcopy(current_weights)
        kept["trained_races"] = max(kept.get("trained_races", 0), total)
        kept["last_updated"] = datetime.datetime.now(JST).strftime("%Y/%m/%d %H:%M")
        return kept


def main():
    print("=" * 60)
    print("🤖 BOAT AI 完全自動学習ロボット 起動")
    print("=" * 60)

    weights = boat_ai.load_weights(WEIGHTS_FILE)
    history = load_history()
    existing_ids = {it.get("id") for it in history if it.get("id")}

    print(f"📦 現在の貯金箱: {len(history)}R / 累計学習: {weights.get('trained_races', 0)}R")

    new_items = collect_finished_races(existing_ids, weights)
    print(f"📥 本日の新規回収: {len(new_items)}R")

    if new_items:
        history.extend(new_items)
        history.sort(key=lambda x: x.get("id", ""))
        save_history(history)

        updated_weights = train_with_validation(history, weights)
        boat_ai.save_weights(updated_weights, WEIGHTS_FILE)
        print(f"✅ 脳みそ保存完了 ({WEIGHTS_FILE})")
    else:
        # 初回で ai_weights.json がまだ無い場合だけ初期ファイルを作成
        if not os.path.exists(WEIGHTS_FILE):
            boat_ai.save_weights(weights, WEIGHTS_FILE)
        print("ℹ️ 新規の終了レースはありませんでした。")

    print("=" * 60)
    print("🏁 自動学習ロボット 完了")
    print("=" * 60)


if __name__ == "__main__":
    main()
