import concurrent.futures
import datetime
import os
import re
import threading
import time
import requests
from bs4 import BeautifulSoup
import streamlit as st
import boat_ai
import gemini_analyst

JST = datetime.timezone(datetime.timedelta(hours=9))
_thread_local = threading.local()

st.set_page_config(
    page_title="BOAT AI",
    page_icon="⚡",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# クラウド運用時（Streamlit Secrets）のAPIキー＆簡易ロックに対応
try:
    if "GEMINI_API_KEY" in st.secrets and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
    APP_PASSWORD = st.secrets.get("APP_PASSWORD", "")
except Exception:
    APP_PASSWORD = ""

# 競艇公式6色（ダークUIで映えるチューニング）
BOAT_STYLE = {
    1: ("#F8FAFC", "#0F172A", "#CBD5E1"),
    2: ("#1E293B", "#F8FAFC", "#475569"),
    3: ("#DC2626", "#FFFFFF", "#EF4444"),
    4: ("#2563EB", "#FFFFFF", "#3B82F6"),
    5: ("#FACC15", "#0F172A", "#EAB308"),
    6: ("#16A34A", "#FFFFFF", "#22C55E"),
}

st.markdown(
    """
<style>
#MainMenu, footer, header { visibility: hidden; }
.stDeployButton { display: none; }

html, body, [class*="css"] {
    font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif;
    font-variant-numeric: tabular-nums;
}
.block-container {
    padding-top: 1.0rem;
    padding-bottom: 3.5rem;
    max-width: 640px;
}

.brand-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 2px 14px 2px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    margin-bottom: 14px;
}
.brand-title {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: 0.06em;
    color: #F8FAFC;
}
.brand-accent { color: #38BDF8; }
.brand-tag {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.1em;
    padding: 4px 9px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.12);
    color: #7DD3FC;
    border: 1px solid rgba(56, 189, 248, 0.3);
}

.stButton > button {
    border-radius: 10px;
    font-weight: 700;
    border: 1px solid rgba(148, 163, 184, 0.22);
    transition: all 0.15s ease;
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #0284C7 0%, #2563EB 100%);
    color: #FFFFFF;
    border: none;
    height: 46px;
    font-size: 15px;
    letter-spacing: 0.04em;
    box-shadow: 0 6px 20px rgba(37, 99, 235, 0.32);
}
.stButton > button[kind="primary"]:hover {
    filter: brightness(1.08);
}

.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: #131C31;
    padding: 5px;
    border-radius: 12px;
    border: 1px solid rgba(148, 163, 184, 0.16);
}
.stTabs [data-baseweb="tab"] {
    flex: 1;
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 13px;
    font-weight: 700;
    color: #94A3B8;
    justify-content: center;
}
.stTabs [aria-selected="true"] {
    background: #1E293B !important;
    color: #F8FAFC !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
}
.stTabs [data-baseweb="tab-highlight"] { display: none; }

.race-hero {
    background: linear-gradient(180deg, #16223A 0%, #11192C 100%);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 14px;
    padding: 14px 16px;
    margin: 14px 0 12px 0;
}
.race-hero-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
}
.race-hero-name {
    font-size: 19px;
    font-weight: 800;
    color: #F8FAFC;
    letter-spacing: 0.02em;
}
.race-hero-date {
    font-size: 12px;
    color: #94A3B8;
    font-weight: 600;
}
.race-hero-sub {
    font-size: 12px;
    color: #94A3B8;
    margin-top: 3px;
}
.chip-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 10px;
}
.info-chip {
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 6px;
    background: rgba(148, 163, 184, 0.12);
    color: #CBD5E1;
    border: 1px solid rgba(148, 163, 184, 0.16);
}
.info-chip-ok {
    background: rgba(16, 185, 129, 0.14);
    color: #6EE7B7;
    border-color: rgba(16, 185, 129, 0.3);
}
.info-chip-warn {
    background: rgba(245, 158, 11, 0.14);
    color: #FCD34D;
    border-color: rgba(245, 158, 11, 0.3);
}
.info-chip-boost {
    background: rgba(56, 189, 248, 0.15);
    color: #7DD3FC;
    border-color: rgba(56, 189, 248, 0.35);
}

.sec-label {
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.09em;
    color: #94A3B8;
    margin: 14px 0 8px 2px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.boat-badge {
    display: inline-flex; align-items: center; justify-content: center;
    width: 28px; height: 28px; border-radius: 7px; font-weight: 900;
    font-size: 14px; line-height: 1; flex-shrink: 0;
    box-shadow: 0 2px 6px rgba(0,0,0,0.3);
}
.boat-badge-sm {
    display: inline-flex; align-items: center; justify-content: center;
    width: 24px; height: 24px; border-radius: 6px; font-weight: 900;
    font-size: 13px; line-height: 1;
}

.racer-card {
    background: #131C31;
    border: 1px solid rgba(148, 163, 184, 0.15);
    border-radius: 12px;
    padding: 11px 13px;
    margin-bottom: 8px;
}
.racer-card-top1 {
    border-color: rgba(56, 189, 248, 0.45);
    background: linear-gradient(135deg, #16243D 0%, #131C31 100%);
}
.racer-top {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.racer-left {
    display: flex; align-items: center; gap: 9px; min-width: 0;
}
.rank-num {
    font-size: 12px; font-weight: 800; color: #64748B; width: 18px; text-align: center;
}
.rank-num-1 { color: #38BDF8; }
.racer-name {
    font-size: 15px; font-weight: 700; color: #F8FAFC;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.class-tag {
    font-size: 10px; font-weight: 800; padding: 1px 5px; border-radius: 4px;
    background: rgba(148, 163, 184, 0.16); color: #CBD5E1; margin-left: 5px;
    vertical-align: middle;
}
.class-a1 { background: rgba(245, 158, 11, 0.2); color: #FCD34D; }
.boost-dot {
    font-size: 10px; font-weight: 700; color: #38BDF8; margin-left: 4px;
}
.prob-val { font-size: 18px; font-weight: 800; color: #F8FAFC; line-height: 1.1; }
.score-sub { font-size: 11px; color: #64748B; font-weight: 600; }

.bar-track {
    width: 100%; height: 4px; border-radius: 999px;
    background: rgba(148, 163, 184, 0.14); margin: 8px 0 7px 0; overflow: hidden;
}
.bar-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #38BDF8 0%, #3B82F6 100%);
}
.metrics-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px;
    font-size: 11px; color: #94A3B8;
}
.metrics-grid b { color: #E2E8F0; font-weight: 700; }

.bet-card {
    background: #131C31;
    border: 1px solid rgba(148, 163, 184, 0.15);
    border-radius: 12px;
    padding: 11px 14px;
    margin-bottom: 8px;
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
}
.bet-card-ev {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.13) 0%, #131C31 75%);
    border: 1px solid rgba(245, 158, 11, 0.48);
}
.bet-odds { font-size: 16px; font-weight: 800; color: #F8FAFC; }
.bet-prob { font-size: 11px; color: #94A3B8; margin-top: 2px; }
.ev-badge {
    display: inline-block; font-size: 11px; font-weight: 800;
    padding: 2px 8px; border-radius: 6px; margin-left: 6px;
}
.ev-high { background: #F59E0B; color: #0F172A; }
.ev-mid { background: rgba(148, 163, 184, 0.18); color: #CBD5E1; }

.bt-summary-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
    margin: 12px 0 14px 0;
}
.bt-sum-card {
    background: linear-gradient(180deg, #16223A 0%, #11192C 100%);
    border: 1px solid rgba(148, 163, 184, 0.2);
    border-radius: 14px;
    padding: 13px 14px;
}
.bt-sum-card-ev {
    border-color: rgba(245, 158, 11, 0.45);
}
.bt-sum-title {
    font-size: 11px;
    font-weight: 800;
    color: #94A3B8;
    letter-spacing: 0.04em;
    margin-bottom: 6px;
}
.bt-sum-roi {
    font-size: 24px;
    font-weight: 900;
    line-height: 1.1;
}
.bt-pos { color: #34D399; }
.bt-neg { color: #F87171; }
.bt-flat { color: #E2E8F0; }
.bt-sum-meta {
    font-size: 11.5px;
    color: #CBD5E1;
    margin-top: 7px;
    line-height: 1.55;
}
.bt-race-card {
    background: #131C31;
    border: 1px solid rgba(148, 163, 184, 0.15);
    border-radius: 12px;
    padding: 11px 13px;
    margin-bottom: 8px;
}
.bt-race-card-hit {
    border-color: rgba(52, 211, 153, 0.55);
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.12) 0%, #131C31 70%);
}
.bt-race-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
}
.bt-race-no {
    font-size: 15px;
    font-weight: 900;
    color: #F8FAFC;
    min-width: 34px;
}
.bt-payout {
    font-size: 14px;
    font-weight: 800;
    color: #FCD34D;
}
.bt-strat-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
    font-size: 12px;
    padding-top: 6px;
    border-top: 1px solid rgba(148, 163, 184, 0.1);
    margin-top: 6px;
}
.bt-pill {
    display: inline-block;
    font-size: 11px;
    font-weight: 800;
    padding: 1px 7px;
    border-radius: 5px;
    white-space: nowrap;
}
.bt-pill-hit { background: rgba(16, 185, 129, 0.22); color: #6EE7B7; }
.bt-pill-miss { background: rgba(148, 163, 184, 0.14); color: #94A3B8; }
.bt-pill-skip { background: rgba(56, 189, 248, 0.12); color: #7DD3FC; }
.bt-combos {
    font-size: 11.5px;
    color: #94A3B8;
    margin-top: 3px;
    word-break: break-word;
}
.bt-hit-comb {
    color: #6EE7B7;
    font-weight: 800;
    text-decoration: underline;
}

.note-box {
    background: rgba(56, 189, 248, 0.06);
    border-left: 3px solid #38BDF8;
    border-radius: 0 10px 10px 0;
    padding: 10px 13px;
    margin-bottom: 12px;
    font-size: 12.5px;
    color: #CBD5E1;
    line-height: 1.65;
}
.ai-panel {
    background: #131C31;
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 14px;
    padding: 16px 18px;
    line-height: 1.75;
    font-size: 14px;
}
.empty-box {
    background: #131C31;
    border: 1px dashed rgba(148, 163, 184, 0.25);
    border-radius: 12px;
    padding: 16px;
    text-align: center;
    font-size: 12.5px;
    color: #94A3B8;
}
</style>
""",
    unsafe_allow_html=True,
)


def boat_badge(num: int, small: bool = False) -> str:
    bg, fg, bd = BOAT_STYLE.get(num, ("#64748B", "#FFFFFF", "#64748B"))
    cls = "boat-badge-sm" if small else "boat-badge"
    return f'<span class="{cls}" style="background:{bg};color:{fg};border:1.5px solid {bd};">{num}</span>'


def combo_html(b1: int, b2: int, b3: int) -> str:
    return (
        f'<span style="display:inline-flex;align-items:center;gap:5px;">'
        f'{boat_badge(b1, True)}<span style="color:#475569;font-weight:800;">-</span>'
        f'{boat_badge(b2, True)}<span style="color:#475569;font-weight:800;">-</span>'
        f'{boat_badge(b3, True)}</span>'
    )


def format_bet_list(bets: list, winning_set: set) -> str:
    if not bets:
        return "買い目なし"
    parts = []
    for c in bets:
        txt = f"{c[0]}-{c[1]}-{c[2]}"
        if c in winning_set:
            parts.append(f'<span class="bt-hit-comb">{txt}</span>')
        else:
            parts.append(txt)
    return " / ".join(parts)


# ============================================================
# 安全寄り高速フェッチャー（Session使い回し＋UTF-8固定＋1回リトライ）
# ============================================================
def get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        sess = requests.Session()
        sess.headers.update(boat_ai.HEADERS)
        _thread_local.session = sess
    return _thread_local.session


def fetch_soup_fast(url: str, retries: int = 1) -> BeautifulSoup:
    sess = get_session()
    last_err = None
    for attempt in range(retries + 1):
        try:
            res = sess.get(url, timeout=10)
            res.raise_for_status()
            res.encoding = "utf-8"
            return BeautifulSoup(res.text, "html.parser")
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.5)
    raise last_err


def parse_racelist_fast(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/racelist?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup_fast(url)

    title_tag = soup.select_one("h2.heading2_titleName")
    race_title = title_tag.get_text(strip=True) if title_tag else "タイトル取得なし"

    tbodies = soup.select("tbody.is-fs12")
    if len(tbodies) < 6:
        raise ValueError("出走表データが見つかりません")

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

        st_lines = boat_ai.clean_lines(tds[3])
        f_count = st_lines[0] if len(st_lines) > 0 else "-"
        l_count = st_lines[1] if len(st_lines) > 1 else "-"
        st_avg = boat_ai.parse_float(st_lines[2]) if len(st_lines) > 2 else None

        nat_lines = boat_ai.clean_lines(tds[4])
        nat_win = boat_ai.parse_float(nat_lines[0]) if len(nat_lines) > 0 else None
        nat_2ren = boat_ai.parse_float(nat_lines[1]) if len(nat_lines) > 1 else None

        loc_lines = boat_ai.clean_lines(tds[5])
        loc_win = boat_ai.parse_float(loc_lines[0]) if len(loc_lines) > 0 else None
        loc_2ren = boat_ai.parse_float(loc_lines[1]) if len(loc_lines) > 1 else None

        mot_lines = boat_ai.clean_lines(tds[6])
        motor_no = mot_lines[0] if len(mot_lines) > 0 else "-"
        motor_2ren = boat_ai.parse_float(mot_lines[1]) if len(mot_lines) > 1 else None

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


def parse_beforeinfo_fast(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/beforeinfo?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup_fast(url)

    exhibit_map = {}
    has_valid_exhibit = False

    tbodies = soup.select("tbody.is-fs12")
    for idx, tbody in enumerate(tbodies[:6], start=1):
        tr = tbody.find("tr")
        tds = tr.find_all("td") if tr else []
        if len(tds) < 8:
            continue

        ex_time = boat_ai.parse_float(tds[4].get_text(strip=True))
        tilt = boat_ai.parse_float(tds[5].get_text(strip=True))
        parts_list = boat_ai.clean_lines(tds[7])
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
            boat_num = boat_ai.parse_float(num_tag.get_text(strip=True))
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


def fetch_trifecta_odds_fast(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/odds3t?rno={race}&jcd={jcd}&hd={date}"
    odds = {}
    try:
        soup = fetch_soup_fast(url)
        tbody = soup.select_one("tbody.is-p3-0")
        if not tbody:
            return odds

        second_boats = [0] * 6
        for tr in tbody.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) == 18:
                for i in range(6):
                    base = i * 3
                    s_num = boat_ai.parse_float(tds[base].get_text(strip=True))
                    t_num = boat_ai.parse_float(tds[base + 1].get_text(strip=True))
                    val = boat_ai.parse_float(tds[base + 2].get_text(strip=True))
                    if s_num is not None:
                        second_boats[i] = int(s_num)
                    if t_num is not None and val is not None and second_boats[i] > 0:
                        odds[(i + 1, second_boats[i], int(t_num))] = val
            elif len(tds) == 12:
                for i in range(6):
                    base = i * 2
                    t_num = boat_ai.parse_float(tds[base].get_text(strip=True))
                    val = boat_ai.parse_float(tds[base + 1].get_text(strip=True))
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


def fetch_trifecta_result_fast(date: str, jcd: str, race: int) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/raceresult?rno={race}&jcd={jcd}&hd={date}"
    try:
        soup = fetch_soup_fast(url)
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


def evaluate_race_fast(date: str, jcd: str, place: str, race: int, bet_unit: int = 100) -> dict:
    res_info = fetch_trifecta_result_fast(date, jcd, race)
    if not res_info.get("finished"):
        return {"race": race, "finished": False, "reason": res_info.get("reason", "")}

    data = parse_racelist_fast(date, jcd, race)
    data["place"] = place

    try:
        before = parse_beforeinfo_fast(date, jcd, race)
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

    odds_map = fetch_trifecta_odds_fast(date, jcd, race)
    _, trifecta_probs, _ = boat_ai.score_boats(data, [])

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


# クラウド公開時の簡易パスワード保護
if APP_PASSWORD:
    if not st.session_state.get("unlocked"):
        st.markdown(
            '<div class="brand-bar"><div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
            '<div class="brand-tag">PRIVATE</div></div>',
            unsafe_allow_html=True,
        )
        pin = st.text_input("ACCESS PIN", type="password", placeholder="パスワードを入力")
        if st.button("ログイン", type="primary", use_container_width=True):
            if pin == APP_PASSWORD:
                st.session_state["unlocked"] = True
                st.rerun()
            else:
                st.error("パスワードが違います")
        st.stop()


# ブランドヘッダー
st.markdown(
    '<div class="brand-bar">'
    '<div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
    '<div class="brand-tag">EV &amp; GEMINI ANALYTICS</div>'
    '</div>',
    unsafe_allow_html=True,
)

# モード切り替え
mode = st.radio(
    "モード切替",
    ["1レース解析", "終了レース一括検証"],
    horizontal=True,
    label_visibility="collapsed",
)

place_names = list(boat_ai.PLACES.keys())
place_labels = [f"{boat_ai.PLACES[p]}  {p}" for p in place_names]
today_jst = datetime.datetime.now(JST).date()


# ============================================================
# モード1：1レース解析（既存機能）
# ============================================================
if mode == "1レース解析":
    if "race_no" not in st.session_state:
        st.session_state["race_no"] = 1

    def go_prev_race():
        if st.session_state["race_no"] > 1:
            st.session_state["race_no"] -= 1

    def go_next_race():
        if st.session_state["race_no"] < 12:
            st.session_state["race_no"] += 1

    c1, c2 = st.columns([3, 2])
    with c1:
        selected_label = st.selectbox("開催場", place_labels, index=3, key="single_place")
        place = selected_label.split()[-1]
    with c2:
        race = st.selectbox(
            "レース",
            list(range(1, 13)),
            key="race_no",
            format_func=lambda x: f"{x}R",
        )

    nav1, nav2 = st.columns(2)
    with nav1:
        st.button("‹ 前のレース", on_click=go_prev_race, use_container_width=True, disabled=(race <= 1))
    with nav2:
        st.button("次のレース ›", on_click=go_next_race, use_container_width=True, disabled=(race >= 12))

    with st.expander("詳細オプション（ボーターズ注目艇・日付・リトライ）", expanded=False):
        picked_date = st.date_input("開催日", value=today_jst, key="single_date")
        date_str = picked_date.strftime("%Y%m%d")

        boaters_labels = st.multiselect(
            "ボーターズ注目艇（評価が高い順に選択）",
            options=[1, 2, 3, 4, 5, 6],
            format_func=lambda n: f"{n}号艇",
        )
        t1, t2 = st.columns(2)
        with t1:
            use_ai = st.toggle("Gemini 展開推理", value=True)
        with t2:
            use_retry = st.toggle("2分おき自動待機", value=False)
        if use_retry:
            st.caption("直前情報が未更新の場合、2分おきに最大4回チェックします（締切15〜13分前用）。")

    run_btn = st.button(f"{place} {race}R を解析する", type="primary", use_container_width=True)

    if run_btn:
        jcd = boat_ai.PLACES[place]
        with st.spinner(f"{place} {race}R の公式データを取得中..."):
            try:
                data = parse_racelist_fast(date_str, jcd, race)
                data["place"] = place
            except Exception as e:
                st.error(f"出走表を取得できませんでした：{e}")
                st.stop()

            max_attempts = 4 if use_retry else 1
            before = None
            wait_box = st.empty()
            for attempt in range(1, max_attempts + 1):
                try:
                    before = parse_beforeinfo_fast(date_str, jcd, race)
                    if before["updated"]:
                        break
                    if attempt < max_attempts:
                        wait_box.info(f"直前情報未更新（{attempt}/{max_attempts}回目）… 2分後に再確認します")
                        time.sleep(120)
                except Exception:
                    if attempt < max_attempts:
                        time.sleep(120)
            wait_box.empty()

            if before:
                data["weather"] = before["weather"]
                data["beforeinfo_updated"] = before["updated"]
                for b in data["boats"]:
                    num = b["boat"]
                    if num in before["exhibit"]:
                        b.update(before["exhibit"][num])
                    if num in before["start_display"]:
                        b.update(before["start_display"][num])

            odds_map = fetch_trifecta_odds_fast(date_str, jcd, race)

        ranked, trifecta_probs, notes = boat_ai.score_boats(data, boaters_labels)
        top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
        ev_list = []
        if odds_map:
            for comb, prob in trifecta_probs.items():
                odd = odds_map.get(comb)
                if odd and prob >= 0.03:
                    ev = prob * odd
                    if ev >= 1.1:
                        ev_list.append((comb, prob, odd, ev))
            ev_list.sort(key=lambda x: x[3], reverse=True)

        ai_report = ""
        if use_ai:
            with st.spinner("Gemini AI が展開と勝負度を解析中..."):
                prompt = gemini_analyst.build_prompt(
                    data, ranked, notes, top_prob, ev_list, odds_map, boaters_labels
                )
                ai_report = gemini_analyst.ask_gemini(prompt)

        st.session_state["last_result"] = {
            "place": place,
            "race": race,
            "date_str": date_str,
            "data": data,
            "ranked": ranked,
            "notes": notes,
            "top_prob": top_prob,
            "ev_list": ev_list,
            "odds_map": odds_map,
            "boaters": boaters_labels,
            "use_ai": use_ai,
            "ai_report": ai_report,
        }

    res = st.session_state.get("last_result")
    if res:
        data = res["data"]
        ranked = res["ranked"]
        notes = res["notes"]
        top_prob = res["top_prob"]
        ev_list = res["ev_list"]
        odds_map = res["odds_map"]
        raw_by_boat = {b["boat"]: b for b in data["boats"]}

        chips = []
        if data.get("beforeinfo_updated"):
            chips.append('<span class="info-chip info-chip-ok">直前情報 反映済</span>')
        else:
            chips.append('<span class="info-chip info-chip-warn">出走表のみ（直前未更新）</span>')
        for k, v in data.get("weather", {}).items():
            if any(w in k for w in ("風速", "波高", "天候", "気温")):
                chips.append(f'<span class="info-chip">{k} {v}</span>')
        if res["boaters"]:
            b_txt = " › ".join(f"{n}号艇" for n in res["boaters"])
            chips.append(f'<span class="info-chip info-chip-boost">注目ブースト {b_txt}</span>')

        d_fmt = f"{res['date_str'][:4]}.{res['date_str'][4:6]}.{res['date_str'][6:]}"
        st.markdown(
            f'<div class="race-hero">'
            f'<div class="race-hero-top">'
            f'<div class="race-hero-name">{res["place"]} {res["race"]}R</div>'
            f'<div class="race-hero-date">{d_fmt}</div>'
            f'</div>'
            f'<div class="race-hero-sub">{data.get("title", "")}</div>'
            f'<div class="chip-row">{"".join(chips)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if notes:
            note_lines = "<br>".join(f"・{n}" for n in notes)
            st.markdown(f'<div class="note-box">{note_lines}</div>', unsafe_allow_html=True)

        if res["use_ai"]:
            tab_bet, tab_rank, tab_ai = st.tabs(["買い目・期待値", "6艇スコア", "AI展開推理"])
        else:
            tab_bet, tab_rank = st.tabs(["買い目・期待値", "6艇スコア"])
            tab_ai = None

        with tab_bet:
            st.markdown(
                '<div class="sec-label"><span>VALUE PICKS（お宝厳選）</span><span>確率3%↑ / EV 1.1↑</span></div>',
                unsafe_allow_html=True,
            )
            if odds_map:
                if ev_list:
                    for (b1, b2, b3), prob, odd, ev in ev_list[:4]:
                        st.markdown(
                            f'<div class="bet-card bet-card-ev">'
                            f'{combo_html(b1, b2, b3)}'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{odd:.1f}倍</span>'
                            f'<span class="ev-badge ev-high">EV {ev:.2f}</span>'
                            f'<div class="bet-prob">AI確率 {prob*100:.2f}%</div>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.markdown(
                        '<div class="empty-box">厳選条件（確率3%↑ ＆ EV 1.1↑）を満たす買い目はありません。<br>見送り（ケン）または本線絞り推奨です。</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.markdown(
                    '<div class="empty-box">オッズ未発売または取得不可のため、期待値計算はスキップされました。</div>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                '<div class="sec-label"><span>TOP PROBABILITY（的中重視6点）</span><span>スジ連動反映</span></div>',
                unsafe_allow_html=True,
            )
            for (b1, b2, b3), prob in top_prob:
                odd = odds_map.get((b1, b2, b3))
                if odd:
                    ev = prob * odd
                    is_ev = ev >= 1.1
                    card_cls = "bet-card bet-card-ev" if is_ev else "bet-card"
                    badge_cls = "ev-badge ev-high" if is_ev else "ev-badge ev-mid"
                    right_html = (
                        f'<span class="bet-odds">{odd:.1f}倍</span>'
                        f'<span class="{badge_cls}">EV {ev:.2f}</span>'
                        f'<div class="bet-prob">AI確率 {prob*100:.2f}%</div>'
                    )
                else:
                    card_cls = "bet-card"
                    right_html = f'<div class="bet-prob">AI確率 {prob*100:.2f}%（オッズなし）</div>'

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'{combo_html(b1, b2, b3)}'
                    f'<div style="text-align:right;">{right_html}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        with tab_rank:
            st.markdown(
                '<div class="sec-label"><span>AI POWER RANKING</span><span>勝率・直前データ</span></div>',
                unsafe_allow_html=True,
            )
            max_prob = max((r["win_prob"] for r in ranked), default=0.5)
            for idx, r in enumerate(ranked, start=1):
                raw = raw_by_boat.get(r["boat"], {})
                ex_s = f"{r['ex_time']:.2f}" if r["ex_time"] is not None else "-"
                st_ex = raw.get("st_exhibit") or "-"
                f_txt = raw.get("F", "-")
                pct = r["win_prob"] * 100
                bar_w = min(100, int(r["win_prob"] / max(max_prob, 0.01) * 100))

                card_cls = "racer-card racer-card-top1" if idx == 1 else "racer-card"
                rank_cls = "rank-num rank-num-1" if idx == 1 else "rank-num"
                c_cls = "class-tag class-a1" if r["class"] == "A1" else "class-tag"
                boost_html = '<span class="boost-dot">●注目</span>' if r["boaters_boost"] > 0 else ""

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="racer-top">'
                    f'<div class="racer-left">'
                    f'<span class="{rank_cls}">{idx}</span>'
                    f'{boat_badge(r["boat"])}'
                    f'<div style="min-width:0;">'
                    f'<span class="racer-name">{r["name"]}</span>'
                    f'<span class="{c_cls}">{r["class"]}</span>{boost_html}'
                    f'</div></div>'
                    f'<div style="text-align:right;flex-shrink:0;">'
                    f'<div class="prob-val">{pct:.1f}%</div>'
                    f'<div class="score-sub">PT {r["score"]:.1f}</div>'
                    f'</div></div>'
                    f'<div class="bar-track"><div class="bar-fill" style="width:{bar_w}%;"></div></div>'
                    f'<div class="metrics-grid">'
                    f'<div>進入 <b>{r["course"]}C</b></div>'
                    f'<div>モータ <b>{r["motor"]:.1f}%</b></div>'
                    f'<div>展示 <b>{ex_s}</b></div>'
                    f'<div>ST <b>{st_ex}</b> {f_txt if f_txt != "F0" else ""}</div>'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )

        if tab_ai is not None:
            with tab_ai:
                st.markdown(
                    '<div class="sec-label"><span>GEMINI RACE ANALYSIS</span><span>展開・勝負度判定</span></div>',
                    unsafe_allow_html=True,
                )
                with st.container():
                    st.markdown(res["ai_report"])


# ============================================================
# モード2：終了レース一括検証（安全寄り並列高速版）
# ============================================================
else:
    bc1, bc2 = st.columns([3, 2])
    with bc1:
        bt_label = st.selectbox("開催場", place_labels, index=11, key="bt_place")
        bt_place = bt_label.split()[-1]
    with bc2:
        bt_date = st.date_input("開催日", value=today_jst, key="bt_date")
        bt_date_str = bt_date.strftime("%Y%m%d")

    rc1, rc2 = st.columns(2)
    with rc1:
        start_r = st.selectbox(
            "開始R",
            list(range(1, 13)),
            index=0,
            format_func=lambda x: f"{x}R から",
            key="bt_start_r",
        )
    with rc2:
        if "bt_end_r" not in st.session_state or st.session_state["bt_end_r"] < start_r:
            st.session_state["bt_end_r"] = 12
        end_r = st.selectbox(
            "終了R",
            list(range(start_r, 13)),
            format_func=lambda x: f"{x}R まで",
            key="bt_end_r",
        )

    stop_on_unfinished = st.toggle("未終了レースが出たら自動ストップ（高速）", value=True)
    st.caption("3レースずつ同時取得して1点100円換算で集計します（Gemini推理はOFF）。")

    bt_run = st.button(
        f"{bt_place} {start_r}R〜{end_r}R を一括検証",
        type="primary",
        use_container_width=True,
    )

    if bt_run:
        jcd = boat_ai.PLACES[bt_place]
        prog = st.progress(0.0)
        status = st.empty()
        rows = []
        errors = []
        target_races = list(range(start_r, end_r + 1))
        total_targets = len(target_races)
        batch_size = 3
        done_count = 0

        def _worker(rno: int) -> dict:
            try:
                return evaluate_race_fast(bt_date_str, jcd, bt_place, rno, bet_unit=100)
            except Exception as e:
                return {"race": rno, "finished": False, "reason": f"エラー: {e}"}

        with concurrent.futures.ThreadPoolExecutor(max_workers=batch_size) as executor:
            for i in range(0, total_targets, batch_size):
                batch = target_races[i:i + batch_size]
                if len(batch) == 1:
                    label_r = f"{batch[0]}R"
                else:
                    label_r = f"{batch[0]}R〜{batch[-1]}R"
                status.info(f"{bt_place} {label_r} を並列取得中… ({done_count}/{total_targets}R 完了)")

                batch_results = list(executor.map(_worker, batch))
                batch_results.sort(key=lambda x: x["race"])

                stop_now = False
                for ev_res in batch_results:
                    done_count += 1
                    if ev_res.get("finished"):
                        rows.append(ev_res)
                    else:
                        errors.append(f"{ev_res['race']}R: {ev_res.get('reason', '未終了')}")
                        if stop_on_unfinished:
                            stop_now = True
                            break

                prog.progress(min(1.0, done_count / total_targets))
                if stop_now:
                    break
                if i + batch_size < total_targets:
                    time.sleep(0.2)

        prog.empty()
        status.empty()

        st.session_state["backtest_result"] = {
            "place": bt_place,
            "date_str": bt_date_str,
            "start_r": start_r,
            "end_r": end_r,
            "rows": rows,
            "errors": errors,
        }

    bt = st.session_state.get("backtest_result")
    if bt:
        rows = bt["rows"]
        errors = bt.get("errors", [])
        d_fmt = f"{bt['date_str'][:4]}.{bt['date_str'][4:6]}.{bt['date_str'][6:]}"

        if not rows:
            err_detail = "<br>".join(errors[:3]) if errors else ""
            st.markdown(
                f'<div class="empty-box">{bt["place"]} {bt["start_r"]}R〜{bt["end_r"]}R（{d_fmt}）の終了済みレースを取得できませんでした。<br>'
                f'<span style="font-size:11px;color:#F87171;">{err_detail}</span></div>',
                unsafe_allow_html=True,
            )
        else:
            total_races = len(rows)
            first_r = rows[0]["race"]
            last_r = rows[-1]["race"]

            ev_bet_races = sum(1 for r in rows if r["ev_cost"] > 0)
            ev_hits = sum(1 for r in rows if r["ev_hit"])
            ev_cost = sum(r["ev_cost"] for r in rows)
            ev_return = sum(r["ev_return"] for r in rows)
            ev_profit = ev_return - ev_cost
            ev_hit_rate = (ev_hits / ev_bet_races * 100) if ev_bet_races > 0 else 0.0
            ev_roi = (ev_return / ev_cost * 100) if ev_cost > 0 else 0.0
            ev_cls = "bt-pos" if ev_profit > 0 else ("bt-neg" if ev_profit < 0 else "bt-flat")

            top_hits = sum(1 for r in rows if r["top_hit"])
            top_cost = sum(r["top_cost"] for r in rows)
            top_return = sum(r["top_return"] for r in rows)
            top_profit = top_return - top_cost
            top_hit_rate = (top_hits / total_races * 100) if total_races > 0 else 0.0
            top_roi = (top_return / top_cost * 100) if top_cost > 0 else 0.0
            top_cls = "bt-pos" if top_profit > 0 else ("bt-neg" if top_profit < 0 else "bt-flat")

            st.markdown(
                f'<div class="race-hero">'
                f'<div class="race-hero-top">'
                f'<div class="race-hero-name">{bt["place"]} {first_r}R〜{last_r}R 答え合わせ</div>'
                f'<div class="race-hero-date">{d_fmt}</div>'
                f'</div>'
                f'<div class="race-hero-sub">{rows[0].get("title", "")}</div>'
                f'<div class="chip-row">'
                f'<span class="info-chip info-chip-ok">終了済 {total_races}R 集計完了</span>'
                f'<span class="info-chip">1点 100円換算</span>'
                f'<span class="info-chip">確定オッズ基準</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            st.markdown(
                f'<div class="bt-summary-grid">'
                f'<div class="bt-sum-card bt-sum-card-ev">'
                f'<div class="bt-sum-title">お宝厳選（最大4点）</div>'
                f'<div class="bt-sum-roi {ev_cls}">{ev_roi:.1f}%</div>'
                f'<div class="bt-sum-meta">'
                f'的中: <b>{ev_hits}/{ev_bet_races}R</b>（{ev_hit_rate:.1f}%）<br>'
                f'見送り: {total_races - ev_bet_races}R<br>'
                f'投資 ¥{ev_cost:,} → 払戻 ¥{ev_return:,}<br>'
                f'収支: <b class="{ev_cls}">{ev_profit:+,}円</b>'
                f'</div></div>'
                f'<div class="bt-sum-card">'
                f'<div class="bt-sum-title">的中重視（上位6点）</div>'
                f'<div class="bt-sum-roi {top_cls}">{top_roi:.1f}%</div>'
                f'<div class="bt-sum-meta">'
                f'的中: <b>{top_hits}/{total_races}R</b>（{top_hit_rate:.1f}%）<br>'
                f'全{total_races}R 投票<br>'
                f'投資 ¥{top_cost:,} → 払戻 ¥{top_return:,}<br>'
                f'収支: <b class="{top_cls}">{top_profit:+,}円</b>'
                f'</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            st.markdown(
                '<div class="sec-label"><span>RACE BY RACE（レース別 答え合わせ）</span><span>緑下線が的中買い目</span></div>',
                unsafe_allow_html=True,
            )

            for r in rows:
                winning_set = {c for c, _ in r["trifecta"]}
                res_badges = " / ".join(combo_html(c[0], c[1], c[2]) for c, _ in r["trifecta"])
                pay_txt = " / ".join(f"¥{p:,}" for _, p in r["trifecta"])

                card_cls = "bt-race-card bt-race-card-hit" if (r["ev_hit"] or r["top_hit"]) else "bt-race-card"
                ev_diff = r["ev_return"] - r["ev_cost"]
                top_diff = r["top_return"] - r["top_cost"]

                if r["ev_cost"] == 0:
                    ev_pill = '<span class="bt-pill bt-pill-skip">見送り</span>'
                elif r["ev_hit"]:
                    ev_pill = f'<span class="bt-pill bt-pill-hit">🎯 的中 {ev_diff:+,}円</span>'
                else:
                    ev_pill = f'<span class="bt-pill bt-pill-miss">外れ -{r["ev_cost"]:,}円</span>'

                if r["top_hit"]:
                    top_pill = f'<span class="bt-pill bt-pill-hit">🎯 的中 {top_diff:+,}円</span>'
                else:
                    top_pill = f'<span class="bt-pill bt-pill-miss">外れ -{r["top_cost"]:,}円</span>'

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="bt-race-head">'
                    f'<div style="display:flex;align-items:center;gap:10px;">'
                    f'<span class="bt-race-no">{r["race"]}R</span>'
                    f'{res_badges}'
                    f'</div>'
                    f'<span class="bt-payout">{pay_txt}</span>'
                    f'</div>'
                    f'<div class="bt-strat-row">'
                    f'<div style="min-width:0;">'
                    f'<b style="color:#FCD34D;">お宝厳選</b>'
                    f'<div class="bt-combos">{format_bet_list(r["ev_bets"], winning_set)}</div>'
                    f'</div>'
                    f'{ev_pill}'
                    f'</div>'
                    f'<div class="bt-strat-row">'
                    f'<div style="min-width:0;">'
                    f'<b style="color:#7DD3FC;">的中重視6点</b>'
                    f'<div class="bt-combos">{format_bet_list(r["top_bets"], winning_set)}</div>'
                    f'</div>'
                    f'{top_pill}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
