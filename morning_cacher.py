import datetime
import json
import re
import time
import boat_ai

JST = datetime.timezone(datetime.timedelta(hours=9))


def fetch_active_places(date_str: str) -> list:
    code_to_place = {code: name for name, code in boat_ai.PLACES.items()}
    url = f"https://boatrace.jp/owpc/pc/race/index?hd={date_str}"
    found = []
    try:
        soup = boat_ai.fetch_soup(url, retries=2, timeout=(10, 20))
        for a in soup.select('a[href*="jcd="]'):
            href = a.get("href", "")
            m = re.search(r"jcd=(\d{2})", href)
            if m:
                name = code_to_place.get(m.group(1))
                if name and name not in found:
                    found.append(name)
    except Exception as e:
        print(f"⚠️ 開催一覧取得エラー: {e}")
    return found


def main():
    now_jst = datetime.datetime.now(JST)
    date_str = now_jst.strftime("%Y%m%d")
    print(f"🌅 朝ロボット起動: {date_str} の出走表を先取りします")

    places = fetch_active_places(date_str)
    print(f"📅 本日の開催場 ({len(places)}場): {places}")

    races_map = {}
    for place in places:
        jcd = boat_ai.PLACES[place]
        ok_cnt = 0
        for rno in range(1, 13):
            try:
                data = boat_ai.parse_racelist(
                    date_str, jcd, rno, use_daily_cache=False, retries=1, timeout=(6, 15)
                )
                data["place"] = place
                races_map[f"{jcd}_{rno:02d}"] = data
                ok_cnt += 1
            except Exception as e:
                print(f"  ⚠️ {place} {rno}R スキップ: {e}")
            time.sleep(0.25)
        print(f"  ✅ {place}: {ok_cnt}R 先取り完了")

    payload = {
        "date": date_str,
        "updated_at": now_jst.strftime("%Y/%m/%d %H:%M"),
        "active_places": places,
        "races": races_map,
    }
    with open(boat_ai.DAILY_CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f"💾 保存完了: 合計 {len(races_map)}R ({boat_ai.DAILY_CACHE_FILE})")


if __name__ == "__main__":
    main()
