import argparse
import copy
import datetime
import json
import math
import os
import re
import sys
import threading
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
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

WEIGHTS_FILE = "ai_weights.json"

DEFAULT_WEIGHTS = {
    "in_strength_mult": 1.0,
    "skill_mult": 1.0,
    "motor_mult": 1.0,
    "st_mult": 1.0,
    "weather_mult": 1.0,
    "suji_mult": 1.0,
    "temperature": 14.5,
    "trained_races": 0,
    "last_updated": "",
    "history": [],
}

WEIGHT_BOUNDS = {
    "in_strength_mult": (0.70, 1.35),
    "skill_mult": (0.70, 1.40),
    "motor_mult": (0.65, 1.50),
    "st_mult": (0.65, 1.45),
    "weather_mult": (0.50, 1.60),
    "suji_mult": (0.50, 1.50),
    "temperature": (11.5, 18.5),
}

WEIGHT_LABELS = {
    "in_strength_mult": "インコース重視度",
    "skill_mult": "選手の実力（勝率・級別）",
    "motor_mult": "モーター＆展示タイム",
    "st_mult": "スタート力＆F持ち警戒",
    "weather_mult": "気象補正（風・波・気温）",
    "suji_mult": "展開のスジ（コース連動）",
    "temperature": "勝負の絞り具合（低いほど本命寄り）",
}

_thread_local = threading.local()


# ============================================================
# 安定通信（25秒タイムアウト＋セッション使い回し＋自動リトライ）
# ============================================================
def get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        sess = requests.Session()
        sess.headers.update(HEADERS)
        _thread_local.session = sess
    return _thread_local.session


def fetch_soup(url: str, retries: int = 2) -> BeautifulSoup:
    sess = get_session()
    last_err = None
    for attempt in range(retries + 1):
        try:
            res = sess.get(url, timeout=(10, 25))
            res.raise_for_status()
            res.encoding = "utf-8"
            return BeautifulSoup(res.text, "html.parser")
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
    raise last_err


def clean_lines(tag) -> list:
    if not tag:
        return []
    return [line.strip() for line in tag.get_text(separator="\n").splitlines() if line.strip()]


def parse_float(text: str, default=None):
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group(0)) if m else default


# ============================================================
# AI重み（自律学習パラメータ）管理
# ============================================================
def sanitize_weights(weights: dict = None) -> dict:
    w = copy.deepcopy(DEFAULT_WEIGHTS)
    if isinstance(weights, dict):
        for k, (lo, hi) in WEIGHT_BOUNDS.items():
            if k in weights:
                try:
                    val = float(weights[k])
                    w[k] = round(max(lo, min(hi, val)), 3)
                except Exception:
                    pass
        if "trained_races" in weights:
            try:
                w["trained_races"] = max(0, int(weights["trained_races"]))
            except Exception:
                pass
        if isinstance(weights.get("last_updated"), str):
            w["last_updated"] = weights["last_updated"]
        if isinstance(weights.get("history"), list):
            w["history"] = weights["history"][-20:]
    return w


def load_weights(filepath: str = WEIGHTS_FILE) -> dict:
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return sanitize_weights(raw)
        except Exception:
            pass
    return copy.deepcopy(DEFAULT_WEIGHTS)


def save_weights(weights: dict, filepath: str = WEIGHTS_FILE) -> bool:
    clean = sanitize_weights(weights)
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


# ============================================================
# 公式データ取得（出走表・直前情報・気象・オッズ・結果）
# ============================================================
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


def classify_wind_direction(wind_code: int) -> str:
    """boatrace公式の風向きコード(is-wind1〜17)を追い風・向かい風・横風に分類"""
    if wind_code == 17:
        return "無風"
    if wind_code in (11, 12, 13, 14, 15):
        return "追い風系"
    if wind_code in (3, 4, 5, 6, 7):
        return "向かい風系"
    if 1 <= wind_code <= 16:
        return "横風系"
    return ""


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

        # 風向きアイコンのクラス（is-wind1〜17）を抽出
        img_tag = unit.select_one("p.weather1_bodyUnitImage")
        if img_tag:
            for cls_name in img_tag.get("class", []):
                m = re.match(r"is-wind(\d+)$", cls_name)
                if m:
                    w_code = int(m.group(1))
                    w_label = classify_wind_direction(w_code)
                    if w_label:
                        weather["風向"] = w_label
                        weather["風向コード"] = str(w_code)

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
    except Exception:
        pass
    return odds


def extract_trifecta_from_block(block) -> list:
    combos = []
    for row in block.select("div.numberSet1_row"):
        txt = row.get_text("", strip=True)
        if "=" in txt or "＝" in txt:
            continue
        nums = [
            int(s.get_text(strip=True))
            for s in row.select("span.numberSet1_number")
            if s.get_text(strip=True).isdigit()
        ]
        if len(nums) == 3:
            combos.append(tuple(nums))

    if not combos:
        raw_txt = block.get_text(" ", strip=True)
        for m in re.finditer(r"([1-6])\s*[-－ー‐−]\s*([1-6])\s*[-－ー‐−]\s*([1-6])", raw_txt):
            combos.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))

    payouts = []
    for sp in block.select("span.is-payout1"):
        digits = re.sub(r"[^\d]", "", sp.get_text(strip=True))
        if digits:
            payouts.append(int(digits))

    if not payouts:
        raw_txt = block.get_text(" ", strip=True)
        for m in re.finditer(r"[¥￥\\]\s*([\d,]+)", raw_txt):
            digits = m.group(1).replace(",", "")
            if digits and int(digits) >= 100:
                payouts.append(int(digits))

    if not combos or not payouts:
        return []

    results = []
    for idx, comb in enumerate(combos):
        pay = payouts[idx] if idx < len(payouts) else payouts[-1]
        results.append((comb, pay))
    return results


def parse_raceresult(date: str, jcd: str, race: int) -> dict:
    """公式レース結果ページから3連単の確定組番・払戻金を取得する"""
    url = f"https://boatrace.jp/owpc/pc/race/raceresult?rno={race}&jcd={jcd}&hd={date}"
    try:
        soup = fetch_soup(url)
    except Exception as e:
        return {"finished": False, "trifecta": [], "reason": f"結果ページ通信エラー: {e}"}

    for tbody in soup.find_all("tbody"):
        tb_txt = re.sub(r"\s+", "", tbody.get_text())
        if "3連単" in tb_txt or "３連単" in tb_txt:
            found = extract_trifecta_from_block(tbody)
            if found:
                return {"finished": True, "trifecta": found, "reason": ""}

    for tr in soup.find_all("tr"):
        tr_txt = re.sub(r"\s+", "", tr.get_text())
        if "3連単" in tr_txt or "３連単" in tr_txt:
            found = extract_trifecta_from_block(tr)
            if found:
                return {"finished": True, "trifecta": found, "reason": ""}

    for tr in soup.find_all("tr"):
        if tr.select("span.is-payout1") or re.search(r"[¥￥\\]\s*[\d,]+", tr.get_text()):
            found = extract_trifecta_from_block(tr)
            if found:
                return {"finished": True, "trifecta": found, "reason": ""}

    return {"finished": False, "trifecta": [], "reason": "確定結果なし（未終了・中止・開催なし）"}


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


def suji_factor(c1: int, c2: int, c3: int, suji_mult: float = 1.0) -> float:
    """競艇特有の『展開のスジ（コース連動）』を学習倍率付きで反映する補正係数"""
    base = 1.0
    if c1 == 1:
        if c2 in (2, 3):
            base *= 1.06
        if c3 in (2, 3, 4):
            base *= 1.03
    elif c1 == 2:
        if c2 == 1:
            base *= 1.12
        elif c2 == 3:
            base *= 1.05
    elif c1 == 3:
        if c2 in (1, 4):
            base *= 1.10
        elif c2 == 2:
            base *= 0.94
    elif c1 == 4:
        if c2 in (1, 5):
            base *= 1.10
        elif c2 in (2, 3):
            base *= 0.93
        if c3 in (1, 5, 6):
            base *= 1.06
    elif c1 == 5:
        if c2 in (1, 6):
            base *= 1.14
        if c3 in (1, 6):
            base *= 1.10
    elif c1 == 6:
        if c2 in (1, 5):
            base *= 1.10
    return max(0.75, 1.0 + (base - 1.0) * suji_mult)


# ============================================================
# リアルタイム気象補正 ＋ 学習パラメータ対応スコア計算
# ============================================================
def extract_weather_metrics(weather: dict) -> dict:
    wind_speed = 0.0
    wave_height = 0.0
    air_temp = None
    water_temp = None
    wind_dir = weather.get("風向", "")

    for k, v in (weather or {}).items():
        if "風速" in k:
            wind_speed = parse_float(v, 0.0) or 0.0
        elif "波高" in k:
            wave_height = parse_float(v, 0.0) or 0.0
        elif "気温" in k:
            air_temp = parse_float(v)
        elif "水温" in k:
            water_temp = parse_float(v)

    return {
        "wind_speed": wind_speed,
        "wave_height": wave_height,
        "air_temp": air_temp,
        "water_temp": water_temp,
        "wind_dir": wind_dir,
    }


def score_boats(data: dict, boaters_picks: list = None, weights: dict = None) -> tuple:
    boaters_picks = boaters_picks or []
    w = sanitize_weights(weights)
    boats = data["boats"]
    place = data.get("place", "")
    in_base = PLACE_IN_STRENGTH.get(place, 20.5) * w["in_strength_mult"]

    ex_times = [b["exhibit_time"] for b in boats if b.get("exhibit_time") is not None]
    avg_ex = sum(ex_times) / len(ex_times) if ex_times else None
    best_ex = min(ex_times) if ex_times else None

    wm = extract_weather_metrics(data.get("weather", {}))
    wind_speed = wm["wind_speed"]
    wave_height = wm["wave_height"]
    air_temp = wm["air_temp"]
    wind_dir = wm["wind_dir"]
    w_mult = w["weather_mult"]

    results = []
    notes = []

    # 気象コンディションによる展開メモ
    if wind_speed >= 5.0:
        dir_txt = f"・{wind_dir}" if wind_dir else ""
        notes.append(f"強風注意（風速 {wind_speed:.0f}m{dir_txt}）：イン信頼度ダウン・センター勢警戒")
    elif wind_speed >= 3.0 and wind_dir == "向かい風系":
        notes.append(f"向かい風（{wind_speed:.0f}m）：まくり決まりやすく3〜4コース警戒")
    elif wind_speed >= 3.0 and wind_dir == "追い風系":
        notes.append(f"追い風（{wind_speed:.0f}m）：イン先行＆2コース差しが効きやすい水面")

    if wave_height >= 5.0:
        notes.append(f"高波警戒（波高 {wave_height:.0f}cm）：荒れ水面につきA1・地元巧者の操縦力重視")

    # 気温×モーター出力の相性補正係数
    temp_motor_boost = 1.0
    if air_temp is not None:
        if air_temp <= 14.0:
            temp_motor_boost = 1.0 + 0.14 * w_mult
            notes.append(f"低温水面（気温 {air_temp:.1f}℃）：モーター出力UP→機力・展示タイム重視")
        elif air_temp >= 28.0:
            temp_motor_boost = 1.0 + 0.10 * w_mult
            notes.append(f"高温水面（気温 {air_temp:.1f}℃）：全体的に出足低下→上位モーターの差が出やすい")

    for b in boats:
        boat_num = b["boat"]
        course = b.get("st_course") or boat_num

        if b.get("st_course") and b["st_course"] != boat_num:
            notes.append(f"進入変化：{boat_num}号艇が {course}コース進入（展示）")

        # 1. コース点＋気象（風速・風向・波高）補正
        if course == 1:
            course_score = in_base
            if wind_speed >= 5.0:
                course_score -= 2.6 * w_mult
            if wind_speed >= 3.0 and wind_dir == "向かい風系":
                course_score -= 1.4 * w_mult
            elif wind_speed >= 3.0 and wind_dir == "追い風系":
                course_score += 0.9 * w_mult
            if wave_height >= 5.0:
                course_score -= 1.8 * w_mult
        else:
            course_score = OUTER_COURSE_BASE.get(course, 0.5)
            if wind_speed >= 5.0 and course in (3, 4):
                course_score += 1.6 * w_mult
            if wind_speed >= 3.0 and wind_dir == "向かい風系" and course in (3, 4):
                course_score += 1.2 * w_mult
            elif wind_speed >= 3.0 and wind_dir == "追い風系" and course == 2:
                course_score += 1.1 * w_mult
            if wave_height >= 5.0 and course in (2, 3, 4):
                course_score += 0.8 * w_mult

        # 2. 選手実力（全国・当地・級別）＋荒れ水面時の操縦力補正
        nat_win = b.get("nat_win") if b.get("nat_win") is not None else 5.0
        loc_win = b.get("loc_win") if b.get("loc_win") is not None else nat_win
        if loc_win == 0.0:
            loc_win = nat_win
        class_bonus = {"A1": 3.2, "A2": 1.4, "B1": 0.0, "B2": -2.5}.get(b.get("class", ""), 0.0)
        skill_score = (nat_win * 3.5 + loc_win * 1.3 + class_bonus) * w["skill_mult"]

        if wave_height >= 5.0:
            if b.get("class") == "A1":
                skill_score += 1.2 * w_mult
            if loc_win >= nat_win + 0.4:
                skill_score += 0.9 * w_mult

        # 3. モーター＆展示タイム（気温との相性を掛け合わせ）
        motor_2ren = b.get("motor_2ren") if b.get("motor_2ren") is not None else 33.0
        motor_score = motor_2ren * 0.20 * w["motor_mult"] * temp_motor_boost
        if air_temp is not None and air_temp >= 28.0 and motor_2ren < 30.0:
            motor_score -= 1.0 * w_mult

        ex_score = 0.0
        ex_t = b.get("exhibit_time")
        if ex_t is not None and avg_ex is not None:
            ex_score = (avg_ex - ex_t) * 55.0 * w["motor_mult"] * temp_motor_boost
            if best_ex is not None and ex_t == best_ex:
                notes.append(f"展示1番時計：{boat_num}号艇（{ex_t:.2f}）")

        tilt = b.get("tilt")
        if tilt is not None and tilt >= 0.5:
            ex_score += 1.2 * w["motor_mult"]
            notes.append(f"チルト跳ね：{boat_num}号艇（{tilt:+.1f}）まくり警戒")

        parts = b.get("parts", "")
        if parts and parts not in ("なし", "-"):
            notes.append(f"部品交換あり：{boat_num}号艇（{parts}）")

        # 4. スタート力＆F/L警戒
        st_avg = b.get("st_avg") if b.get("st_avg") is not None else 0.17
        st_score = (0.17 - st_avg) * 50.0 * w["st_mult"]

        f_str = str(b.get("F", ""))
        if "F2" in f_str:
            st_score -= 6.5 * w["st_mult"]
            notes.append(f"F2持ち警戒：{boat_num}号艇（スタート慎重リスク大）")
        elif "F1" in f_str:
            st_score -= 2.5 * w["st_mult"]

        st_ex_val, is_f, is_l = parse_st_exhibit(b.get("st_exhibit", ""))
        if is_l:
            st_score -= 3.5 * w["st_mult"]
            notes.append(f"展示出遅れ(L)：{boat_num}号艇")
        elif is_f:
            st_score += 0.5 * w["st_mult"]
            notes.append(f"展示F：{boat_num}号艇（行き足良好だが本番注意）")
        elif st_ex_val is not None:
            if st_ex_val <= 0.10:
                st_score += 1.8 * w["st_mult"]
            elif st_ex_val >= 0.25:
                st_score -= 2.2 * w["st_mult"]

        # 5. ボーターズ注目艇ブースト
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

    temperature = w["temperature"]
    max_s = max(r["score"] for r in results)
    weights_exp = {r["boat"]: math.exp((r["score"] - max_s) / temperature) for r in results}
    sum_w = sum(weights_exp.values())
    for r in results:
        r["win_prob"] = weights_exp[r["boat"]] / sum_w

    # 展開のスジ（コース連動）を組み込んだ3連単確率計算
    boat_to_course = {r["boat"]: r["course"] for r in results}
    trifecta_probs = {}
    boats_list = [r["boat"] for r in results]

    for b1 in boats_list:
        p1 = weights_exp[b1] / sum_w
        rem1 = sum_w - weights_exp[b1]
        c1 = boat_to_course[b1]
        raw_pairs = {}
        for b2 in boats_list:
            if b2 == b1:
                continue
            p2 = weights_exp[b2] / rem1
            rem2 = rem1 - weights_exp[b2]
            c2 = boat_to_course[b2]
            for b3 in boats_list:
                if b3 == b1 or b3 == b2:
                    continue
                p3 = weights_exp[b3] / rem2
                c3 = boat_to_course[b3]
                raw_pairs[(b2, b3)] = p2 * p3 * suji_factor(c1, c2, c3, w["suji_mult"])
        pair_sum = sum(raw_pairs.values())
        for (b2, b3), val in raw_pairs.items():
            trifecta_probs[(b1, b2, b3)] = p1 * (val / pair_sum)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results, trifecta_probs, notes


# ============================================================
# 市場オッズの歪み分析（割安お宝＆売れすぎ罠検知）
# ============================================================
def analyze_market_distortion(trifecta_probs: dict, odds_map: dict) -> dict:
    if not odds_map:
        return {
            "ev_picks": [],
            "overbet_traps": [],
            "detail_map": {},
            "has_odds": False,
        }

    valid_odds = {c: o for c, o in odds_map.items() if o and o > 0}
    inv_sum = sum(1.0 / o for o in valid_odds.values())
    if inv_sum <= 0:
        return {
            "ev_picks": [],
            "overbet_traps": [],
            "detail_map": {},
            "has_odds": False,
        }

    detail_map = {}
    ev_candidates = []
    trap_candidates = []

    for comb, prob in trifecta_probs.items():
        odd = valid_odds.get(comb)
        if not odd:
            continue

        market_prob = (1.0 / odd) / inv_sum
        ev = prob * odd
        edge = prob - market_prob
        value_ratio = (prob / market_prob) if market_prob > 0 else 1.0

        if ev >= 1.10 and prob >= 0.03 and value_ratio >= 1.20:
            tag = "お宝歪み"
        elif ev >= 1.10 and prob >= 0.03:
            tag = "期待値◎"
        elif ev < 0.85 and market_prob >= 0.04 and value_ratio <= 0.82:
            tag = "売れすぎ注意"
        else:
            tag = "適正"

        info = {
            "comb": comb,
            "prob": prob,
            "odd": odd,
            "market_prob": market_prob,
            "ev": ev,
            "edge": edge,
            "value_ratio": value_ratio,
            "tag": tag,
        }
        detail_map[comb] = info

        if prob >= 0.03 and ev >= 1.10:
            # 期待値と歪み倍率の両方を加味したスコア順
            rank_score = ev * 0.72 + value_ratio * 0.28
            ev_candidates.append((rank_score, comb, prob, odd, ev))

        if tag == "売れすぎ注意":
            trap_candidates.append(info)

    ev_candidates.sort(key=lambda x: x[0], reverse=True)
    ev_picks = [(c, p, o, e) for _, c, p, o, e in ev_candidates]

    trap_candidates.sort(key=lambda x: x["market_prob"], reverse=True)

    return {
        "ev_picks": ev_picks,
        "overbet_traps": trap_candidates[:3],
        "detail_map": detail_map,
        "has_odds": True,
    }


# ============================================================
# 1レース一括検証（自律学習用の生レコード付き）
# ============================================================
def evaluate_race(
    date: str,
    jcd: str,
    place: str,
    race: int,
    bet_unit: int = 100,
    weights: dict = None,
) -> dict:
    """1レース分の終了結果とAI買い目を照合して収支＋学習用データを返す"""
    res_info = parse_raceresult(date, jcd, race)
    if not res_info.get("finished"):
        return {"race": race, "finished": False, "reason": res_info.get("reason", "")}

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
    _, trifecta_probs, _ = score_boats(data, [], weights=weights)
    distortion = analyze_market_distortion(trifecta_probs, odds_map)

    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    top_bets = [comb for comb, _ in top_prob]
    ev_bets = [comb for comb, _, _, _ in distortion["ev_picks"][:4]]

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
        "raw_record": {
            "race": race,
            "data": data,
            "odds_map": odds_map,
            "trifecta": res_info["trifecta"],
        },
    }


# ============================================================
# 自律学習エンジン（答え合わせ結果からパラメータを自動最適化）
# ============================================================
def _evaluate_weights_on_records(race_records: list, w: dict, bet_unit: int = 100) -> dict:
    total = len(race_records)
    if total == 0:
        return {
            "objective": -999.0,
            "avg_log_prob": 0.0,
            "ev_roi": 0.0,
            "ev_hits": 0,
            "ev_bet_races": 0,
            "top_roi": 0.0,
            "top_hits": 0,
            "total_races": 0,
        }

    log_prob_sum = 0.0
    ev_cost = 0
    ev_return = 0
    ev_hits = 0
    ev_bet_races = 0
    top_cost = 0
    top_return = 0
    top_hits = 0

    for rec in race_records:
        data = rec["data"]
        odds_map = rec["odds_map"]
        winning_map = dict(rec["trifecta"])
        win_combos = list(winning_map.keys())
        win_first_boats = {c[0] for c in win_combos}

        ranked, trifecta_probs, _ = score_boats(data, [], weights=w)
        win_prob_map = {r["boat"]: r["win_prob"] for r in ranked}

        # 実際の1着と3連単に対する予測精度（対数尤度）
        p_first = sum(win_prob_map.get(b, 0.0) for b in win_first_boats)
        p_tri = sum(trifecta_probs.get(c, 0.0) for c in win_combos)
        log_prob_sum += 0.55 * math.log(max(p_first, 1e-4)) + 0.45 * math.log(max(p_tri, 1e-5))

        # 買い目シミュレーション
        top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
        top_bets = [c for c, _ in top_prob]
        top_cost += len(top_bets) * bet_unit
        t_ret = sum(winning_map[c] * bet_unit // 100 for c in top_bets if c in winning_map)
        top_return += t_ret
        if t_ret > 0:
            top_hits += 1

        dist = analyze_market_distortion(trifecta_probs, odds_map)
        ev_bets = [c for c, _, _, _ in dist["ev_picks"][:4]]
        if ev_bets:
            ev_bet_races += 1
            ev_cost += len(ev_bets) * bet_unit
            e_ret = sum(winning_map[c] * bet_unit // 100 for c in ev_bets if c in winning_map)
            ev_return += e_ret
            if e_ret > 0:
                ev_hits += 1

    avg_log_prob = log_prob_sum / total
    ev_roi = (ev_return / ev_cost * 100.0) if ev_cost > 0 else 0.0
    top_roi = (top_return / top_cost * 100.0) if top_cost > 0 else 0.0

    # 少ないレース数での暴走（過学習）を防ぐ正則化ペナルティ
    reg = 0.0
    for k in ("in_strength_mult", "skill_mult", "motor_mult", "st_mult", "weather_mult", "suji_mult"):
        reg += (w[k] - DEFAULT_WEIGHTS[k]) ** 2
    reg += ((w["temperature"] - DEFAULT_WEIGHTS["temperature"]) / 6.0) ** 2

    # 予測の正確さ（メイン）＋ 回収率の改善（サブ） - 暴走防止
    roi_bonus = (min(ev_roi, 250.0) / 100.0) * 0.10 + (min(top_roi, 200.0) / 100.0) * 0.08
    objective = avg_log_prob + roi_bonus - 0.18 * reg

    return {
        "objective": round(objective, 4),
        "avg_log_prob": round(avg_log_prob, 4),
        "ev_roi": round(ev_roi, 1),
        "ev_hits": ev_hits,
        "ev_bet_races": ev_bet_races,
        "top_roi": round(top_roi, 1),
        "top_hits": top_hits,
        "total_races": total,
    }


def train_weights_from_races(race_records: list, current_weights: dict = None) -> dict:
    """終了レース群から座標探索で重みを安全にチューニングする"""
    base_w = sanitize_weights(current_weights)
    before_metrics = _evaluate_weights_on_records(race_records, base_w)

    if not race_records:
        return {
            "improved": False,
            "before": before_metrics,
            "after": before_metrics,
            "new_weights": base_w,
            "changes": ["学習対象の終了レースがありません。"],
        }

    best_w = copy.deepcopy(base_w)
    best_metrics = copy.deepcopy(before_metrics)

    # 1パス目：やや大きめの幅で方向を探す → 2パス目：細かく仕上げる
    step_schedules = [
        {
            "in_strength_mult": 0.08,
            "skill_mult": 0.08,
            "motor_mult": 0.10,
            "st_mult": 0.10,
            "weather_mult": 0.12,
            "suji_mult": 0.12,
            "temperature": 1.0,
        },
        {
            "in_strength_mult": 0.04,
            "skill_mult": 0.04,
            "motor_mult": 0.05,
            "st_mult": 0.05,
            "weather_mult": 0.06,
            "suji_mult": 0.06,
            "temperature": 0.5,
        },
    ]

    for steps in step_schedules:
        for param, delta in steps.items():
            lo, hi = WEIGHT_BOUNDS[param]
            for direction in (-1, 1):
                cand_w = copy.deepcopy(best_w)
                new_val = round(max(lo, min(hi, best_w[param] + direction * delta)), 3)
                if new_val == best_w[param]:
                    continue
                cand_w[param] = new_val
                cand_m = _evaluate_weights_on_records(race_records, cand_w)
                if cand_m["objective"] > best_metrics["objective"] + 1e-4:
                    best_w = cand_w
                    best_metrics = cand_m

    # 学習メタデータを更新
    jst = datetime.timezone(datetime.timedelta(hours=9))
    now_str = datetime.datetime.now(jst).strftime("%Y/%m/%d %H:%M")
    best_w["trained_races"] = base_w.get("trained_races", 0) + len(race_records)
    best_w["last_updated"] = now_str
    hist = list(base_w.get("history", []))
    hist.append({
        "time": now_str,
        "races": len(race_records),
        "before_ev_roi": before_metrics["ev_roi"],
        "after_ev_roi": best_metrics["ev_roi"],
        "before_top_roi": before_metrics["top_roi"],
        "after_top_roi": best_metrics["top_roi"],
    })
    best_w["history"] = hist[-20:]

    changes = []
    for k, label in WEIGHT_LABELS.items():
        if abs(best_w[k] - base_w[k]) >= 0.01:
            arrow = "アップ ⬆" if best_w[k] > base_w[k] else "ダウン ⬇"
            changes.append(f"{label}：{base_w[k]:.2f} → {best_w[k]:.2f}（{arrow}）")

    improved = best_metrics["objective"] > before_metrics["objective"] + 1e-4
    if not changes:
        changes.append("今の設定が一番バランスが良いため、大きく変えずに維持しました。")

    return {
        "improved": improved,
        "before": before_metrics,
        "after": best_metrics,
        "new_weights": best_w,
        "changes": changes,
    }


def main():
    today_str = datetime.datetime.now().strftime("%Y%m%d")
    parser = argparse.ArgumentParser(description="競艇AI Ver.3（気象補正＋オッズ歪み＋自律学習）")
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

    weights = load_weights()
    data = parse_racelist(args.date, jcd, args.race)
    data["place"] = args.place
    before = parse_beforeinfo(args.date, jcd, args.race)
    data["weather"] = before["weather"]
    data["beforeinfo_updated"] = before["updated"]
    for b in data["boats"]:
        num = b["boat"]
        if num in before["exhibit"]:
            b.update(before["exhibit"][num])
        if num in before["start_display"]:
            b.update(before["start_display"][num])

    odds_map = fetch_trifecta_odds(args.date, jcd, args.race)
    ranked, trifecta_probs, notes = score_boats(data, boaters_picks, weights=weights)
    distortion = analyze_market_distortion(trifecta_probs, odds_map)
    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]

    print(f"🚤 {args.date} {args.place} {args.race}R / 学習済:{weights['trained_races']}R")
    for idx, r in enumerate(ranked, start=1):
        print(f"{idx}位 {r['boat']}号艇 {r['name']} ({r['win_prob']*100:.1f}%)")
    if args.ai:
        import gemini_analyst
        prompt = gemini_analyst.build_prompt(
            data, ranked, notes, top_prob, distortion["ev_picks"], odds_map, boaters_picks, distortion, weights
        )
        print(gemini_analyst.ask_gemini(prompt))


if __name__ == "__main__":
    main()
