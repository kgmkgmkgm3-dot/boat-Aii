import argparse
import datetime
import json
import math
import re
import sys
import time
import requests
from bs4 import BeautifulSoup

PLACES = {
    "桐生": "01", "戸田": "02", "江戸川": "03", "平和島": "04",
    "多摩川": "05", "浜名湖": "06", "蒲郡": "07", "常滑": "08",
    "津": "09", "三国": "10", "びわこ": "11", "住之江": "12",
    "尼崎": "13", "鳴門": "14", "丸亀": "15", "児島": "16",
    "宮島": "17", "徳山": "18", "下関": "19", "若松": "20",
    "芦屋": "21", "福岡": "22", "唐津": "23", "大村": "24",
}

PLACE_IN_STRENGTH = {
    "桐生": 19.5, "戸田": 15.5, "江戸川": 15.0, "平和島": 16.5,
    "多摩川": 19.0, "浜名湖": 19.0, "蒲郡": 21.0, "常滑": 21.0,
    "津": 21.0, "三国": 20.5, "びわこ": 19.5, "住之江": 22.0,
    "尼崎": 22.5, "鳴門": 19.0, "丸亀": 21.5, "児島": 21.5,
    "宮島": 21.5, "徳山": 25.0, "下関": 23.5, "若松": 21.5,
    "芦屋": 24.0, "福岡": 20.0, "唐津": 21.0, "大村": 26.0,
}

OUTER_COURSE_BASE = {2: 11.5, 3: 10.0, 4: 8.0, 5: 4.0, 6: 0.5}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def fetch_soup(url: str) -> BeautifulSoup:
    res = requests.get(url, headers=HEADERS, timeout=15)
    res.raise_for_status()
    res.encoding = res.apparent_encoding or "utf-8"
    return BeautifulSoup(res.text, "html.parser")


def clean_lines(tag) -> list:
    if not tag:
        return []
    return [line.strip() for line in tag.get_text(separator="\n").splitlines() if line.strip()]


def parse_float(text: str, default=None):
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group(0)) if m else default


def parse_racelist(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/racelist?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup(url)

    title_tag = soup.select_one("h2.heading2_titleName")
    race_title = title_tag.get_text(strip=True) if title_tag else "タイトル取得なし"

    tbodies = soup.select("tbody.is-fs12")
    if len(tbodies) < 6:
        raise ValueError("出走表データが見つかりません（開催なし、または日付・場・R番号を確認してください）")

    boats = []
    for idx, tbody in enumerate(tbodies[:6], start=1):
        tr = tbody.find("tr")
        tds = tr.find_all("td") if tr else []
        if len(tds) < 8:
            continue

        cell_text = tds[2].get_text(" ", strip=True)
        reg_m = re.search(r"\b(\d{4})\b", cell_text)
        cls_m = re.search(r"\b(A1|A2|B1|B2)\b", cell_text)
        reg_no = reg_m.group(1) if reg_m else ""
        racer_class = cls_m.group(1) if cls_m else "--"

        name_tag = tds[2].select_one("div.is-fs18 a") or tds[2].select_one("div.is-fs18")
        racer_name = re.sub(r"\s+", " ", name_tag.get_text(strip=True)) if name_tag else ""

        st_lines = clean_lines(tds[3])
        f_count = st_lines[0] if len(st_lines) > 0 else "-"
        l_count = st_lines[1] if len(st_lines) > 1 else "-"
        st_avg = parse_float(st_lines[2]) if len(st_lines) > 2 else None

        nat_lines = clean_lines(tds[4])
        nat_win = parse_float(nat_lines[0]) if len(nat_lines) > 0 else None
        nat_2ren = parse_float(nat_lines[1]) if len(nat_lines) > 1 else None

        loc_lines = clean_lines(tds[5])
        loc_win = parse_float(loc_lines[0]) if len(loc_lines) > 0 else None
        loc_2ren = parse_float(loc_lines[1]) if len(loc_lines) > 1 else None

        mot_lines = clean_lines(tds[6])
        motor_no = mot_lines[0] if len(mot_lines) > 0 else "-"
        motor_2ren = parse_float(mot_lines[1]) if len(mot_lines) > 1 else None

        boats.append({
            "boat": idx,
            "reg_no": reg_no,
            "class": racer_class,
            "name": racer_name,
            "F": f_count,
            "L": l_count,
            "st_avg": st_avg,
            "nat_win": nat_win,
            "nat_2ren": nat_2ren,
            "loc_win": loc_win,
            "loc_2ren": loc_2ren,
            "motor_no": motor_no,
            "motor_2ren": motor_2ren,
            "exhibit_time": None,
            "tilt": None,
            "parts": "",
            "st_course": None,
            "st_exhibit": None,
        })

    return {
        "date": date,
        "jcd": jcd,
        "race": race,
        "title": race_title,
        "weather": {},
        "boats": boats,
    }


def parse_beforeinfo(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/beforeinfo?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup(url)

    exhibit_map = {}
    has_valid_exhibit = False

    tbodies = soup.select("tbody.is-fs12")
    for idx, tbody in enumerate(tbodies[:6], start=1):
        tr = tbody.find("tr")
        tds = tr.find_all("td") if tr else []
        if len(tds) < 8:
            continue

        ex_time = parse_float(tds[4].get_text(strip=True))
        tilt = parse_float(tds[5].get_text(strip=True))
        parts_list = clean_lines(tds[7])
        parts_str = "・".join(parts_list) if parts_list else "なし"

        if ex_time is not None:
            has_valid_exhibit = True

        exhibit_map[idx] = {
            "exhibit_time": ex_time,
            "tilt": tilt,
            "parts": parts_str,
        }

    st_map = {}
    course_rows = soup.select("div.table1_boatImage1")
    for course_idx, row in enumerate(course_rows[:6], start=1):
        num_tag = row.select_one("span.table1_boatImage1Number")
        time_tag = row.select_one("span.table1_boatImage1Time")
        if num_tag:
            boat_num = parse_float(num_tag.get_text(strip=True))
            if boat_num is not None:
                st_text = time_tag.get_text(strip=True) if time_tag else "-"
                st_map[int(boat_num)] = {
                    "st_course": course_idx,
                    "st_exhibit": st_text,
                }

    weather = {}
    for unit in soup.select("div.weather1_bodyUnit"):
        label = unit.select_one("span.weather1_bodyUnitLabelTitle")
        val = unit.select_one("span.weather1_bodyUnitLabelData")
        if label and val:
            weather[label.get_text(strip=True)] = val.get_text(strip=True)

    return {
        "updated": has_valid_exhibit,
        "exhibit": exhibit_map,
        "start_display": st_map,
        "weather": weather,
    }


def fetch_trifecta_odds(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/odds3t?rno={race}&jcd={jcd}&hd={date}"
    odds = {}
    try:
        soup = fetch_soup(url)
        tbody = soup.select_one("tbody.is-p3-0")
        if not tbody:
            return odds

        second_boats = [0] * 6
        for tr in tbody.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) == 18:
                for i in range(6):
                    base = i * 3
                    s_num = parse_float(tds[base].get_text(strip=True))
                    t_num = parse_float(tds[base + 1].get_text(strip=True))
                    val = parse_float(tds[base + 2].get_text(strip=True))
                    if s_num is not None:
                        second_boats[i] = int(s_num)
                    if t_num is not None and val is not None and second_boats[i] > 0:
                        odds[(i + 1, second_boats[i], int(t_num))] = val
            elif len(tds) == 12:
                for i in range(6):
                    base = i * 2
                    t_num = parse_float(tds[base].get_text(strip=True))
                    val = parse_float(tds[base + 1].get_text(strip=True))
                    if t_num is not None and val is not None and second_boats[i] > 0:
                        odds[(i + 1, second_boats[i], int(t_num))] = val
    except Exception as e:
        print(f"⚠️ オッズ取得エラー（確率予想のみで続行します）: {e}")
    return odds


def parse_raceresult(date: str, jcd: str, race: int) -> dict:
    """公式レース結果ページから3連単の確定組番・払戻金を取得する"""
    url = f"https://boatrace.jp/owpc/pc/race/raceresult?rno={race}&jcd={jcd}&hd={date}"
    try:
        soup = fetch_soup(url)
    except Exception as e:
        return {"finished": False, "trifecta": [], "error": str(e)}

    combos = []
    payouts = []

    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 3:
            continue
        head_txt = re.sub(r"\s+", "", cells[0].get_text(strip=True))
        if head_txt in ("3連単", "３連単"):
            combo_td = cells[1]
            payout_td = cells[2]

            rows = combo_td.select("div.numberSet1_row")
            for row in rows:
                nums = [
                    int(s.get_text(strip=True))
                    for s in row.select("span.numberSet1_number")
                    if s.get_text(strip=True).isdigit()
                ]
                if len(nums) == 3:
                    combos.append(tuple(nums))

            if not combos:
                raw_combo = combo_td.get_text(" ", strip=True)
                for m in re.finditer(r"([1-6])\s*[-－ー]\s*([1-6])\s*[-－ー]\s*([1-6])", raw_combo):
                    combos.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))

            for sp in payout_td.select("span.is-payout1"):
                digits = re.sub(r"[^\d]", "", sp.get_text(strip=True))
                if digits:
                    payouts.append(int(digits))

            if not payouts:
                raw_pay = payout_td.get_text(" ", strip=True)
                for m in re.finditer(r"[¥￥]?\s*([\d,]+)", raw_pay):
                    digits = m.group(1).replace(",", "")
                    if digits and int(digits) >= 100:
                        payouts.append(int(digits))
            break

    if not combos or not payouts:
        return {"finished": False, "trifecta": []}

    trifecta_results = []
    for idx, comb in enumerate(combos):
        pay = payouts[idx] if idx < len(payouts) else payouts[-1]
        trifecta_results.append((comb, pay))

    return {
        "finished": True,
        "trifecta": trifecta_results,
    }


def parse_st_exhibit(st_text: str):
    if not st_text or st_text == "-":
        return None, False, False
    is_f = "F" in st_text.upper()
    is_l = "L" in st_text.upper()
    m = re.search(r"\.?\d+", st_text)
    if not m:
        return None, is_f, is_l
    raw = m.group(0)
    val = float("0" + raw) if raw.startswith(".") else float(raw)
    if val >= 1.0:
        val = val / 100.0
    return val, is_f, is_l


def suji_factor(c1: int, c2: int, c3: int) -> float:
    """競艇特有の『展開のスジ（コース連動）』をマイルドに反映する補正係数"""
    mult = 1.0
    if c1 == 1:
        if c2 in (2, 3): mult *= 1.06
        if c3 in (2, 3, 4): mult *= 1.03
    elif c1 == 2:
        if c2 == 1: mult *= 1.12
        elif c2 == 3: mult *= 1.05
    elif c1 == 3:
        if c2 in (1, 4): mult *= 1.10
        elif c2 == 2: mult *= 0.94
    elif c1 == 4:
        if c2 in (1, 5): mult *= 1.10
        elif c2 in (2, 3): mult *= 0.93
        if c3 in (1, 5, 6): mult *= 1.06
    elif c1 == 5:
        if c2 in (1, 6): mult *= 1.14
        if c3 in (1, 6): mult *= 1.10
    elif c1 == 6:
        if c2 in (1, 5): mult *= 1.10
    return mult


def score_boats(data: dict, boaters_picks: list) -> tuple:
    boats = data["boats"]
    place = data.get("place", "")
    in_base = PLACE_IN_STRENGTH.get(place, 20.5)

    ex_times = [b["exhibit_time"] for b in boats if b.get("exhibit_time") is not None]
    avg_ex = sum(ex_times) / len(ex_times) if ex_times else None
    best_ex = min(ex_times) if ex_times else None

    wind_speed = 0.0
    for k, v in data.get("weather", {}).items():
        if "風速" in k:
            wind_speed = parse_float(v, 0.0) or 0.0

    results = []
    notes = []
    if wind_speed >= 5.0:
        notes.append(f"強風注意（風速 {wind_speed:.0f}m）：イン信頼度ダウン・センター警戒")

    for b in boats:
        boat_num = b["boat"]
        course = b.get("st_course") or boat_num

        if b.get("st_course") and b["st_course"] != boat_num:
            notes.append(f"進入変化：{boat_num}号艇が {course}コース進入（展示）")

        if course == 1:
            course_score = in_base - (2.5 if wind_speed >= 5.0 else 0.0)
        else:
            course_score = OUTER_COURSE_BASE.get(course, 0.5)
            if wind_speed >= 5.0 and course in (3, 4):
                course_score += 1.5

        nat_win = b.get("nat_win") if b.get("nat_win") is not None else 5.0
        loc_win = b.get("loc_win") if b.get("loc_win") is not None else nat_win
        if loc_win == 0.0:
            loc_win = nat_win
        class_bonus = {"A1": 3.2, "A2": 1.4, "B1": 0.0, "B2": -2.5}.get(b.get("class", ""), 0.0)
        skill_score = nat_win * 3.5 + loc_win * 1.3 + class_bonus

        motor_2ren = b.get("motor_2ren") if b.get("motor_2ren") is not None else 33.0
        motor_score = motor_2ren * 0.20

        ex_score = 0.0
        ex_t = b.get("exhibit_time")
        if ex_t is not None and avg_ex is not None:
            ex_score = (avg_ex - ex_t) * 55.0
            if best_ex is not None and ex_t == best_ex:
                notes.append(f"展示1番時計：{boat_num}号艇（{ex_t:.2f}）")

        tilt = b.get("tilt")
        if tilt is not None and tilt >= 0.5:
            ex_score += 1.2
            notes.append(f"チルト跳ね：{boat_num}号艇（{tilt:+.1f}）まくり警戒")

        parts = b.get("parts", "")
        if parts and parts not in ("なし", "-"):
            notes.append(f"部品交換あり：{boat_num}号艇（{parts}）")

        st_avg = b.get("st_avg") if b.get("st_avg") is not None else 0.17
        st_score = (0.17 - st_avg) * 50.0

        f_str = str(b.get("F", ""))
        if "F2" in f_str:
            st_score -= 6.5
            notes.append(f"F2持ち警戒：{boat_num}号艇（スタート慎重リスク大）")
        elif "F1" in f_str:
            st_score -= 2.5

        st_ex_val, is_f, is_l = parse_st_exhibit(b.get("st_exhibit", ""))
        if is_l:
            st_score -= 3.5
            notes.append(f"展示出遅れ(L)：{boat_num}号艇")
        elif is_f:
            st_score += 0.5
            notes.append(f"展示F：{boat_num}号艇（行き足良好だが本番注意）")
        elif st_ex_val is not None:
            if st_ex_val <= 0.10:
                st_score += 1.8
            elif st_ex_val >= 0.25:
                st_score -= 2.2

        boaters_bonus = 0.0
        if boat_num in boaters_picks:
            rank = boaters_picks.index(boat_num)
            boaters_bonus = [6.0, 3.8, 2.2, 1.2, 0.8, 0.4][min(rank, 5)]

        total = course_score + skill_score + motor_score + ex_score + st_score + boaters_bonus
        results.append({
            "boat": boat_num,
            "name": b["name"],
            "class": b["class"],
            "course": course,
            "motor": motor_2ren,
            "ex_time": ex_t,
            "score": round(total, 2),
            "boaters_boost": boaters_bonus,
        })

    temperature = 14.5
    max_s = max(r["score"] for r in results)
    weights = {r["boat"]: math.exp((r["score"] - max_s) / temperature) for r in results}
    sum_w = sum(weights.values())
    for r in results:
        r["win_prob"] = weights[r["boat"]] / sum_w

    # 展開のスジ（コース連動）を組み込んだ3連単確率計算
    boat_to_course = {r["boat"]: r["course"] for r in results}
    trifecta_probs = {}
    boats_list = [r["boat"] for r in results]

    for b1 in boats_list:
        p1 = weights[b1] / sum_w
        rem1 = sum_w - weights[b1]
        c1 = boat_to_course[b1]
        raw_pairs = {}
        for b2 in boats_list:
            if b2 == b1:
                continue
            p2 = weights[b2] / rem1
            rem2 = rem1 - weights[b2]
            c2 = boat_to_course[b2]
            for b3 in boats_list:
                if b3 == b1 or b3 == b2:
                    continue
                p3 = weights[b3] / rem2
                c3 = boat_to_course[b3]
                raw_pairs[(b2, b3)] = p2 * p3 * suji_factor(c1, c2, c3)
        pair_sum = sum(raw_pairs.values())
        for (b2, b3), val in raw_pairs.items():
            trifecta_probs[(b1, b2, b3)] = p1 * (val / pair_sum)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results, trifecta_probs, notes


def evaluate_race(date: str, jcd: str, place: str, race: int, bet_unit: int = 100) -> dict:
    """1レース分の終了結果とAI買い目を照合して収支を返す"""
    res_info = parse_raceresult(date, jcd, race)
    if not res_info.get("finished"):
        return {"race": race, "finished": False}

    data = parse_racelist(date, jcd, race)
    data["place"] = place

    try:
        before = parse_beforeinfo(date, jcd, race)
        data["weather"] = before["weather"]
        data["beforeinfo_updated"] = before["updated"]
        for b in data["boats"]:
            num = b["boat"]
            if num in before["exhibit"]:
                b.update(before["exhibit"][num])
            if num in before["start_display"]:
                b.update(before["start_display"][num])
    except Exception:
        data["beforeinfo_updated"] = False

    odds_map = fetch_trifecta_odds(date, jcd, race)
    _, trifecta_probs, _ = score_boats(data, [])

    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    top_bets = [comb for comb, _ in top_prob]

    ev_list = []
    if odds_map:
        for comb, prob in trifecta_probs.items():
            odd = odds_map.get(comb)
            if odd and prob >= 0.03:
                ev = prob * odd
                if ev >= 1.1:
                    ev_list.append((comb, prob, odd, ev))
        ev_list.sort(key=lambda x: x[3], reverse=True)
    ev_bets = [comb for comb, _, _, _ in ev_list[:4]]

    winning_map = dict(res_info["trifecta"])

    top_cost = len(top_bets) * bet_unit
    top_return = sum(winning_map[c] * bet_unit // 100 for c in top_bets if c in winning_map)
    top_hit = any(c in winning_map for c in top_bets)

    ev_cost = len(ev_bets) * bet_unit
    ev_return = sum(winning_map[c] * bet_unit // 100 for c in ev_bets if c in winning_map)
    ev_hit = any(c in winning_map for c in ev_bets)

    return {
        "race": race,
        "finished": True,
        "title": data.get("title", ""),
        "trifecta": res_info["trifecta"],
        "top_bets": top_bets,
        "top_cost": top_cost,
        "top_return": top_return,
        "top_hit": top_hit,
        "ev_bets": ev_bets,
        "ev_cost": ev_cost,
        "ev_return": ev_return,
        "ev_hit": ev_hit,
    }


def main():
    today_str = datetime.datetime.now().strftime("%Y%m%d")
    parser = argparse.ArgumentParser(description="競艇AI Ver.2（スジ舟券連動＋直前リトライ＋厳選期待値）")
    parser.add_argument("--place", required=True, help="開催場 (例: 平和島)")
    parser.add_argument("--race", required=True, type=int, help="レース番号 (1〜12)")
    parser.add_argument("--date", default=today_str, help=f"開催日 YYYYMMDD (省略時は今日: {today_str})")
    parser.add_argument("--retry", action="store_true", help="直前情報が未更新なら2分おきに最大4回リトライ")
    parser.add_argument("--boaters", default="", help="ボーターズ注目艇 (例: 1,4,3)")
    parser.add_argument("--ai", action="store_true", help="Gemini AIによる展開推理＆勝負度判定を実行する")
    args = parser.parse_args()

    jcd = PLACES.get(args.place)
    if not jcd:
        print(f"❌ 場名エラー: '{args.place}' が見つかりません。")
        sys.exit(1)

    boaters_picks = []
    if args.boaters:
        for tok in args.boaters.split(","):
            tok = tok.strip()
            if tok.isdigit() and 1 <= int(tok) <= 6 and int(tok) not in boaters_picks:
                boaters_picks.append(int(tok))

    print("=" * 70)
    print(f"🚤 競艇AI Ver.2（スジ連動版）: {args.date} {args.place} 第{args.race}R")
    print("=" * 70)

    try:
        data = parse_racelist(args.date, jcd, args.race)
        data["place"] = args.place
        print(f"🏆 {data['title']}")
    except Exception as e:
        print(f"❌ 出走表取得エラー: {e}")
        sys.exit(1)

    time.sleep(1)

    max_attempts = 4 if args.retry else 1
    before = None
    for attempt in range(1, max_attempts + 1):
        try:
            before = parse_beforeinfo(args.date, jcd, args.race)
            if before["updated"]:
                print(f"✅ 直前情報取得OK（{attempt}回目）")
                break
            if attempt < max_attempts:
                print(f"⏳ 直前情報未更新（{attempt}/{max_attempts}回目）→ 2分後に再確認します...")
                time.sleep(120)
            else:
                print("⚠️ 直前情報未更新のため出走表データのみで予想します。")
        except Exception as e:
            print(f"⚠️ 直前情報エラー（{attempt}回目）: {e}")
            if attempt < max_attempts:
                time.sleep(120)

    if before:
        data["weather"] = before["weather"]
        data["beforeinfo_updated"] = before["updated"]
        for b in data["boats"]:
            num = b["boat"]
            if num in before["exhibit"]:
                b.update(before["exhibit"][num])
            if num in before["start_display"]:
                b.update(before["start_display"][num])

    with open("latest_race.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    if data["weather"]:
        print("🌊 水面気象: " + " / ".join(f"{k}:{v}" for k, v in data["weather"].items()))
    if boaters_picks:
        print(f"🔥 ボーターズ注目ブースト: {' > '.join(f'{n}号艇' for n in boaters_picks)}")

    ranked, trifecta_probs, notes = score_boats(data, boaters_picks)

    print("\n【 1. AI総合戦闘力 ＆ 予測勝率 】")
    print("-" * 70)
    print("順位 | 枠 | 級 | 選手名         | 進入 | モータ | 展示 | スコア | 勝率")
    print("-" * 70)
    for idx, r in enumerate(ranked, start=1):
        ex_s = f"{r['ex_time']:.2f}" if r["ex_time"] is not None else " -  "
        boost = " ★" if r["boaters_boost"] > 0 else ""
        print(
            f" {idx}位 |  {r['boat']} | {r['class']:2} | {r['name']:<10} | "
            f" {r['course']}C  | {r['motor']:4.1f}% | {ex_s} | {r['score']:6.2f} | {r['win_prob']*100:4.1f}%{boost}"
        )

    if notes:
        print("\n【 2. 展開・直前チェックポイント 】")
        for n in notes:
            print(f"  ・{n}")

    time.sleep(1)
    print("\n⏳ 3連単オッズを取得中...")
    odds_map = fetch_trifecta_odds(args.date, jcd, args.race)

    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    print("\n【 3. 的中重視（スジ反映・AI確率上位 6点） 】")
    for (b1, b2, b3), prob in top_prob:
        odd = odds_map.get((b1, b2, b3))
        if odd:
            ev = prob * odd
            mark = "🔥" if ev >= 1.1 else "  "
            print(f"  {mark} {b1}-{b2}-{b3} | 確率: {prob*100:5.2f}% | オッズ: {odd:6.1f}倍 | 期待値: {ev:.2f}")
        else:
            print(f"     {b1}-{b2}-{b3} | 確率: {prob*100:5.2f}% | オッズ: 未取得")

    if odds_map:
        # ゴミ穴排除（確率3%以上 ＆ 期待値1.1以上のみ厳選）
        ev_list = []
        for comb, prob in trifecta_probs.items():
            odd = odds_map.get(comb)
            if odd and prob >= 0.03:
                ev = prob * odd
                if ev >= 1.1:
                    ev_list.append((comb, prob, odd, ev))
        ev_list.sort(key=lambda x: x[3], reverse=True)

        print("\n【 4. 回収率重視（ゴミ穴排除・確率3%↑＆期待値1.1↑ 厳選最大4点） 】")
        if ev_list:
            for (b1, b2, b3), prob, odd, ev in ev_list[:4]:
                print(f"  💎 {b1}-{b2}-{b3} | 確率: {prob*100:5.2f}% | オッズ: {odd:6.1f}倍 | 期待値: {ev:.2f}")
        else:
            print("  ※ 厳選条件（確率3%↑＆期待値1.1↑）を満たす買い目なし → 無理に買わず見送りor本命絞り推奨")
    else:
        print("\n⚠️ オッズ未発売または取得不可のため期待値計算をスキップしました。")

    print("=" * 70)

    if args.ai:
        import gemini_analyst
        print("\n🧠 Gemini AIが展開シナリオと勝負度を推理中...")
        ev_for_ai = ev_list if odds_map else []
        prompt = gemini_analyst.build_prompt(data, ranked, notes, top_prob, ev_for_ai, odds_map, boaters_picks)
        report = gemini_analyst.ask_gemini(prompt)
        print("\n" + "=" * 70)
        print("🔥 Gemini AI 展開推理 ＆ 最終勝負判定")
        print("=" * 70)
        print(report)
        print("=" * 70)


if __name__ == "__main__":
    main()
