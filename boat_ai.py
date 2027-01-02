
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

PLACE_PROFILES = {
    "桐生":   {"water": "淡水", "in_base": 19.5, "wind_vuln": 1.05, "makuri_bias": 1.08, "note": "淡水・赤城おろし注意、センターまくり決まりやすい"},
    "戸田":   {"water": "淡水", "in_base": 15.5, "wind_vuln": 1.15, "makuri_bias": 1.25, "note": "日本一狭い淡水・イン受難で3〜4コースまくり天国"},
    "江戸川": {"water": "汽水", "in_base": 15.0, "wind_vuln": 1.45, "makuri_bias": 1.18, "note": "日本一の難水面・川の流れ＆向かい風で波乱多発"},
    "平和島": {"water": "海水", "in_base": 16.5, "wind_vuln": 1.25, "makuri_bias": 1.16, "note": "イン弱め・2コース差し＆センターまくりが効く"},
    "多摩川": {"water": "淡水", "in_base": 19.0, "wind_vuln": 0.90, "makuri_bias": 1.12, "note": "日本一の静水面（淡水）・スピード戦＆軽量機力重視"},
    "浜名湖": {"water": "汽水", "in_base": 19.0, "wind_vuln": 1.10, "makuri_bias": 1.12, "note": "広い水面でまくり差し決まりやすい・強風時は荒れ注意"},
    "蒲郡":   {"water": "汽水", "in_base": 21.0, "wind_vuln": 0.95, "makuri_bias": 1.08, "note": "広くスピード戦になりやすいナイター・機力差が出やすい"},
    "常滑":   {"water": "海水", "in_base": 21.0, "wind_vuln": 1.15, "makuri_bias": 1.02, "note": "追い風はイン鉄板・向かい風強まるとダッシュ警戒"},
    "津":     {"water": "汽水", "in_base": 21.0, "wind_vuln": 1.15, "makuri_bias": 1.04, "note": "風の影響を受けやすい・追い風イン有利、向かい風波乱"},
    "三国":   {"water": "淡水", "in_base": 20.5, "wind_vuln": 1.10, "makuri_bias": 1.05, "note": "淡水プール型・モーニングはイン強いが風吹くと差し警戒"},
    "びわこ": {"water": "淡水", "in_base": 19.5, "wind_vuln": 1.20, "makuri_bias": 1.06, "note": "淡水でうねりが出やすく2コース差し・地元巧者が強い"},
    "住之江": {"water": "淡水", "in_base": 22.0, "wind_vuln": 0.85, "makuri_bias": 0.98, "note": "硬い淡水でイン堅調・2・3着は機力とターン力勝負"},
    "尼崎":   {"water": "淡水", "in_base": 22.5, "wind_vuln": 0.95, "makuri_bias": 1.04, "note": "静かな淡水プール・イン強いが3コースまくり差しも怖い"},
    "鳴門":   {"water": "海水", "in_base": 19.0, "wind_vuln": 1.20, "makuri_bias": 1.15, "note": "海水＆潮の影響あり・イン流れやすく2差し・3まくり警戒"},
    "丸亀":   {"water": "海水", "in_base": 21.5, "wind_vuln": 1.10, "makuri_bias": 1.06, "note": "海水ナイター・潮位変化あり、センター自在戦に注意"},
    "児島":   {"water": "海水", "in_base": 21.5, "wind_vuln": 1.15, "makuri_bias": 1.04, "note": "潮の干満差が大きい海水・満潮時はイン、干潮時はスピード戦"},
    "宮島":   {"water": "海水", "in_base": 21.5, "wind_vuln": 1.15, "makuri_bias": 1.05, "note": "干満差の大きい海水・イン基本だが潮変わりで荒れ注意"},
    "徳山":   {"water": "海水", "in_base": 25.0, "wind_vuln": 0.95, "makuri_bias": 0.94, "note": "全国屈指のイン天国・1着固定から2・3着ヒモ選びがカギ"},
    "下関":   {"water": "海水", "in_base": 23.5, "wind_vuln": 1.05, "makuri_bias": 0.98, "note": "イン優勢の海水ナイター・機力上位のセンター押さえ必須"},
    "若松":   {"water": "海水", "in_base": 21.5, "wind_vuln": 1.15, "makuri_bias": 1.05, "note": "海水ナイター・強風時の1マークうねりで外枠ヒモ荒れ注意"},
    "芦屋":   {"water": "淡水", "in_base": 24.0, "wind_vuln": 0.95, "makuri_bias": 0.96, "note": "モーニング淡水イン強水面・軽快な機力とST勝負"},
    "福岡":   {"water": "汽水", "in_base": 20.0, "wind_vuln": 1.25, "makuri_bias": 1.06, "note": "独特なうねり水面・イン張り切れず2コース差しが全国屈指"},
    "唐津":   {"water": "淡水", "in_base": 21.0, "wind_vuln": 1.10, "makuri_bias": 1.06, "note": "広大な淡水モーニング・イン基本だが伸び型センター注意"},
    "大村":   {"water": "海水", "in_base": 26.0, "wind_vuln": 0.90, "makuri_bias": 0.92, "note": "日本一のイン最強水面・基本イン軸、強風時のみ穴警戒"},
}

PLACE_BRANCHES = {
    "桐生": "群馬", "戸田": "埼玉", "江戸川": "東京", "平和島": "東京",
    "多摩川": "東京", "浜名湖": "静岡", "蒲郡": "愛知", "常滑": "愛知",
    "津": "三重", "三国": "福井", "びわこ": "滋賀", "住之江": "大阪",
    "尼崎": "兵庫", "鳴門": "徳島", "丸亀": "香川", "児島": "岡山",
    "宮島": "広島", "徳山": "山口", "下関": "山口", "若松": "福岡",
    "芦屋": "福岡", "福岡": "福岡", "唐津": "佐賀", "大村": "長崎",
}
ALL_BRANCHES = sorted(set(PLACE_BRANCHES.values()), key=len, reverse=True)
MAJOR_PARTS_KEYWORDS = ("リング", "ピストン", "シリンダ", "ギヤ", "キャブレタ", "電気", "クランク", "キャリア")

PLACE_IN_STRENGTH = {p: info["in_base"] for p, info in PLACE_PROFILES.items()}
OUTER_COURSE_BASE = {2: 11.5, 3: 10.0, 4: 8.0, 5: 4.0, 6: 0.5}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
    "Referer": "https://www.boatrace.jp/",
}

WEIGHTS_FILE = "ai_weights.json"
DAILY_CACHE_FILE = "daily_cache.json"
SELECTION_PROFILE_FILE = "selection_profile.json"

DEFAULT_SELECTION_PROFILE = {
    "version": 2,
    "updated_at": "",
    "trained_races": 0,
    "global_top6_hit_rate": 0.0,
    "global_non_torigami_rate": 0.0,
    "global_top6_roi": 0.0,
    "pattern_bonuses": {
        "in_a1_bonus": 8.0,
        "sashi2_bonus": 7.5,
        "center3_balance": 4.0,
        "motor_gap_bonus": 6.0,
        "torigami_penalty": 18.0,
        "f_risk_penalty": 14.0,
    },
    "fav_odds_bands": {
        "low": {"label": "1番人気7倍未満", "races": 0, "hit_rate": 0.0, "non_torigami_rate": 0.0, "roi": 0.0, "bonus": 0.0},
        "mid": {"label": "1番人気7〜12倍", "races": 0, "hit_rate": 0.0, "non_torigami_rate": 0.0, "roi": 0.0, "bonus": 0.0},
        "high": {"label": "1番人気12倍以上", "races": 0, "hit_rate": 0.0, "non_torigami_rate": 0.0, "roi": 0.0, "bonus": 0.0},
    },
    "recent_7d": {
        "races": 0,
        "in_rate": 0.0,
        "sashi2_rate": 0.0,
        "makuri_rate": 0.0,
        "venues": {},
    },
    "venues": {},
}

DEFAULT_WEIGHTS = {
    "in_strength_mult": 1.0,
    "skill_mult": 1.0,
    "motor_mult": 1.0,
    "st_mult": 1.0,
    "weather_mult": 1.0,
    "weight_mult": 1.0,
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
    "weight_mult": (0.40, 1.60),
    "suji_mult": (0.50, 1.50),
    "temperature": (11.5, 18.5),
}

WEIGHT_LABELS = {
    "in_strength_mult": "インコース重視度（場別クセ含む）",
    "skill_mult": "選手の実力（勝率・2連率・級別）",
    "motor_mult": "モーター＆展示タイム",
    "st_mult": "スタート力・壁の厚さ・F警戒",
    "weather_mult": "気象補正（風向・風速・波高・気温）",
    "weight_mult": "体重×水質（淡水/海水）バランス",
    "suji_mult": "展開のスジ（まくり・差し連動）",
    "temperature": "勝負の絞り具合（低いほど本命寄り）",
}

_thread_local = threading.local()
_daily_cache_mem = {"mtime": None, "data": None}


def get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        sess = requests.Session()
        sess.headers.update(HEADERS)
        _thread_local.session = sess
    return _thread_local.session


def fetch_soup(url: str, retries: int = 2, timeout=(10, 25)) -> BeautifulSoup:
    sess = get_session()
    last_err = None
    for attempt in range(retries + 1):
        try:
            res = sess.get(url, timeout=timeout)
            res.raise_for_status()
            res.encoding = "utf-8"
            return BeautifulSoup(res.text, "html.parser")
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    raise last_err


def fetch_active_places_safe(date_str: str) -> dict:
    """開催中の全レース場を取得し、全レース中止・順延の会場だけを自動除外して返す"""
    code_to_place = {code: name for name, code in PLACES.items()}
    urls = [
        f"https://www.boatrace.jp/owpc/pc/race/index?hd={date_str}",
        f"https://boatrace.jp/owpc/pc/race/index?hd={date_str}",
    ]
    active = []
    canceled = []
    soup = None
    last_err = None
    for url in urls:
        try:
            soup = fetch_soup(url, retries=1, timeout=(8, 15))
            break
        except Exception as e:
            last_err = e
    if soup is None:
        print(f"⚠️ 開催場一覧取得エラー({date_str}): {last_err}")
        return {"active": [], "canceled": []}
    try:
        # 1会場＝1行(tr)単位で判定（複数会場が1つのtbodyにまとまっていても誤除外しない）
        for tr in soup.select("tr"):
            links = tr.select('a[href*="jcd="]')
            if not links:
                continue
            row_jcds = []
            for a in links:
                m = re.search(r"jcd=(\d{2})", a.get("href", ""))
                if m and m.group(1) not in row_jcds:
                    row_jcds.append(m.group(1))
            if len(row_jcds) != 1:
                continue
            name = code_to_place.get(row_jcds[0])
            if not name:
                continue
            row_text = tr.get_text(" ", strip=True)
            is_partial = bool(re.search(r"\d+R以降.*(中止|順延)", row_text))
            is_full_cancel = (("中止" in row_text) or ("順延" in row_text)) and (not is_partial)
            if is_full_cancel:
                if name not in canceled:
                    canceled.append(name)
            else:
                if name not in active:
                    active.append(name)

        # 万一 tr 単位で取れなかった場合のフォールバック
        if not active and not canceled:
            for a in soup.select('a[href*="jcd="]'):
                m = re.search(r"jcd=(\d{2})", a.get("href", ""))
                if m:
                    name = code_to_place.get(m.group(1))
                    if name and name not in active:
                        active.append(name)
    except Exception:
        pass
    active = [p for p in active if p not in canceled]
    return {"active": active, "canceled": canceled}


def load_daily_cache_file(filepath: str = DAILY_CACHE_FILE) -> dict:
    if not os.path.exists(filepath):
        return {}
    try:
        mtime = os.path.getmtime(filepath)
        if _daily_cache_mem["mtime"] == mtime and isinstance(_daily_cache_mem["data"], dict):
            return _daily_cache_mem["data"]
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            _daily_cache_mem["mtime"] = mtime
            _daily_cache_mem["data"] = data
            return data
    except Exception:
        pass
    return {}


def get_cached_racelist(date: str, jcd: str, race: int):
    cache = load_daily_cache_file()
    if cache.get("date") != date:
        return None
    key = f"{jcd}_{int(race):02d}"
    item = (cache.get("races") or {}).get(key)
    if item:
        return copy.deepcopy(item)
    return None


def clean_lines(tag) -> list:
    if not tag:
        return []
    return [line.strip() for line in tag.get_text(separator="\n").splitlines() if line.strip()]


def parse_float(text, default=None):
    if isinstance(text, (int, float)):
        return float(text)
    m = re.search(r"-?\d+(?:\.\d+)?", str(text or ""))
    return float(m.group(0)) if m else default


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


def normalize_orig_exhibit(orig_exhibit: dict = None) -> dict:
    clean = {}
    if not isinstance(orig_exhibit, dict):
        return clean

    ranges = {
        "isshu": (20.0, 50.0),
        "mawari": (2.0, 15.0),
        "chokusen": (2.0, 15.0),
    }

    for k, vals in orig_exhibit.items():
        try:
            b_num = int(k)
        except Exception:
            continue
        if not (1 <= b_num <= 6) or not isinstance(vals, dict):
            continue

        entry = {}
        for field, (lo, hi) in ranges.items():
            raw_v = vals.get(field)
            v = None
            if raw_v is not None and raw_v != "":
                try:
                    fv = float(raw_v)
                    if lo <= fv <= hi:
                        v = round(fv, 2)
                except Exception:
                    pass
            entry[field] = v
        if any(entry[f] is not None for f in ("isshu", "mawari", "chokusen")):
            clean[b_num] = entry
    return clean


def evaluate_orig_exhibit_tags(orig_clean: dict) -> dict:
    if not orig_clean:
        return {}

    def _stats(field):
        vals = [d[field] for d in orig_clean.values() if d.get(field) is not None]
        if len(vals) < 2:
            return None, None
        return sum(vals) / len(vals), min(vals)

    avg_i, best_i = _stats("isshu")
    avg_m, best_m = _stats("mawari")
    avg_c, best_c = _stats("chokusen")

    out = {}
    for b_num in range(1, 7):
        d = orig_clean.get(b_num, {})
        vi = d.get("isshu")
        vm = d.get("mawari")
        vc = d.get("chokusen")

        is_best_i = (vi is not None and best_i is not None and abs(vi - best_i) < 0.001)
        is_best_m = (vm is not None and best_m is not None and abs(vm - best_m) < 0.001)
        is_best_c = (vc is not None and best_c is not None and abs(vc - best_c) < 0.001)

        tags = []
        if is_best_i:
            tags.append("🥇 1周最速")
        elif vi is not None and avg_i is not None and (avg_i - vi) >= 0.12:
            tags.append("⚡ 1周良好")

        if is_best_c:
            tags.append("🚀 伸び足◎")
        elif vc is not None and avg_c is not None and (avg_c - vc) >= 0.06:
            tags.append("伸び良好")

        if is_best_m:
            tags.append("🌀 回り足◎")
        elif vm is not None and avg_m is not None and (avg_m - vm) >= 0.06:
            tags.append("回り足良")

        if not tags:
            slow_cnt = 0
            if vi is not None and avg_i is not None and (vi - avg_i) >= 0.15:
                slow_cnt += 1
            if vm is not None and avg_m is not None and (vm - avg_m) >= 0.08:
                slow_cnt += 1
            if vc is not None and avg_c is not None and (vc - avg_c) >= 0.08:
                slow_cnt += 1
            label = "やや劣勢" if slow_cnt >= 2 else "普通"
        else:
            label = "・".join(tags[:2])

        out[b_num] = {
            "isshu": vi,
            "mawari": vm,
            "chokusen": vc,
            "label": label,
            "is_best_isshu": is_best_i,
            "is_best_mawari": is_best_m,
            "is_best_chokusen": is_best_c,
        }
    return out


def parse_racelist(
    date: str,
    jcd: str,
    race: int,
    use_daily_cache: bool = True,
    retries: int = 2,
    timeout=(10, 25),
) -> dict:
    if use_daily_cache:
        cached = get_cached_racelist(date, jcd, race)
        if cached:
            return cached

    url = f"https://boatrace.jp/owpc/pc/race/racelist?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup(url, retries=retries, timeout=timeout)

    title_tag = soup.select_one("h2.heading2_titleName")
    race_title = title_tag.get_text(strip=True) if title_tag else "タイトル取得なし"

    deadline = ""
    for tr in soup.select("tr"):
        if "締切予定時刻" in tr.get_text("", strip=True):
            times = []
            for td in tr.find_all("td"):
                for hh, mm in re.findall(r"\b(\d{1,2}):(\d{2})\b", td.get_text(strip=True)):
                    times.append(f"{int(hh):02d}:{int(mm):02d}")
            if len(times) >= race:
                deadline = times[race - 1]
            break

    tbodies = soup.select("tbody.is-fs12")
    if len(tbodies) < 6:
        raise ValueError("出走表データが見つかりません（開催なし、または日付・場・R番号を確認してください）")

    boats = []
    for idx, tbody in enumerate(tbodies[:6], start=1):
        trs = tbody.find_all("tr")
        tr = trs[0] if trs else None
        tds = tr.find_all("td") if tr else []
        if len(tds) < 8:
            continue

        cell_text = tds[2].get_text(" ", strip=True)
        reg_m = re.search(r"\b(\d{4})\b", cell_text)
        cls_m = re.search(r"\b(A1|A2|B1|B2)\b", cell_text)
        reg_no = reg_m.group(1) if reg_m else ""
        racer_class = cls_m.group(1) if cls_m else "--"

        branch = ""
        for br in ALL_BRANCHES:
            if br in cell_text:
                branch = br
                break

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

        # 今節成績（4行目の着順マスから1〜6着を抽出）
        series_results = []
        if len(trs) >= 4:
            for td_res in trs[3].find_all("td"):
                txt_r = td_res.get_text(strip=True)
                if txt_r in ("1", "2", "3", "4", "5", "6"):
                    series_results.append(int(txt_r))

        boats.append({
            "boat": idx, "reg_no": reg_no, "class": racer_class, "name": racer_name,
            "branch": branch, "series_results": series_results,
            "F": f_count, "L": l_count, "st_avg": st_avg,
            "nat_win": nat_win, "nat_2ren": nat_2ren,
            "loc_win": loc_win, "loc_2ren": loc_2ren,
            "motor_no": motor_no, "motor_2ren": motor_2ren,
            "weight": None, "exhibit_time": None, "tilt": None,
            "parts": "", "st_course": None, "st_exhibit": None,
        })

    return {
        "date": date, "jcd": jcd, "race": race, "title": race_title,
        "deadline": deadline, "weather": {}, "boats": boats,
    }


def is_race_finished_by_deadline(
    date_str: str, deadline_str: str, now_jst: datetime.datetime = None
) -> bool:
    """当日レースの締切予定時刻（HH:MM）を過ぎているか判定（過去日・未来日・未取得はFalse）"""
    if not date_str or not deadline_str:
        return False
    jst = datetime.timezone(datetime.timedelta(hours=9))
    now = now_jst or datetime.datetime.now(jst)
    if str(date_str) != now.strftime("%Y%m%d"):
        return False
    m = re.search(r"(\d{1,2}):(\d{2})", str(deadline_str))
    if not m:
        return False
    h, mm = int(m.group(1)), int(m.group(2))
    return (now.hour, now.minute) >= (h, mm)


def classify_wind_direction(wind_code: int) -> str:
    if wind_code == 17:
        return "無風"
    if wind_code in (11, 12, 13, 14, 15):
        return "追い風系"
    if wind_code in (3, 4, 5, 6, 7):
        return "向かい風系"
    if 1 <= wind_code <= 16:
        return "横風系"
    return ""


def parse_beforeinfo(date: str, jcd: str, race: int, retries: int = 2, timeout=(10, 25)) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/beforeinfo?rno={race}&jcd={jcd}&hd={date}"
    soup = fetch_soup(url, retries=retries, timeout=timeout)

    exhibit_map = {}
    has_valid_exhibit = False

    tbodies = soup.select("tbody.is-fs12")
    for idx, tbody in enumerate(tbodies[:6], start=1):
        trs = tbody.find_all("tr")
        tr = trs[0] if trs else None
        tds = tr.find_all("td") if tr else []
        if len(tds) < 8:
            continue

        weight_txt = tds[3].get_text(strip=True)
        weight_val = parse_float(weight_txt)
        if weight_val is not None and not (38.0 <= weight_val <= 75.0):
            weight_val = None
        if weight_val is not None and len(trs) >= 3:
            adj_td = trs[2].find("td")
            if adj_td:
                adj_val = parse_float(adj_td.get_text(strip=True))
                if adj_val is not None and 0.0 < adj_val <= 5.0:
                    weight_val = round(weight_val + adj_val, 1)

        ex_time = parse_float(tds[4].get_text(strip=True))
        tilt = parse_float(tds[5].get_text(strip=True))
        parts_list = clean_lines(tds[7])
        parts_str = "・".join(parts_list) if parts_list else "なし"

        if ex_time is not None:
            has_valid_exhibit = True

        exhibit_map[idx] = {
            "weight": weight_val, "exhibit_time": ex_time,
            "tilt": tilt, "parts": parts_str,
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
                st_map[int(boat_num)] = {"st_course": course_idx, "st_exhibit": st_text}

    weather = {}
    for unit in soup.select("div.weather1_bodyUnit"):
        label = unit.select_one("span.weather1_bodyUnitLabelTitle")
        val = unit.select_one("span.weather1_bodyUnitLabelData")
        if label and val:
            weather[label.get_text(strip=True)] = val.get_text(strip=True)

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

    page_txt = soup.get_text(" ", strip=True)
    if "安定板" in page_txt:
        weather["安定板"] = "使用"
    if "1200m" in page_txt or "１２００" in page_txt:
        weather["周回短縮"] = "1200m"

    return {
        "updated": has_valid_exhibit, "exhibit": exhibit_map,
        "start_display": st_map, "weather": weather,
    }


def fetch_trifecta_odds(date: str, jcd: str, race: int, retries: int = 2, timeout=(10, 25)) -> dict:
    url = f"https://boatrace.jp/owpc/pc/race/odds3t?rno={race}&jcd={jcd}&hd={date}"
    odds = {}
    try:
        soup = fetch_soup(url, retries=retries, timeout=timeout)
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


def suji_factor(
    c1: int, c2: int, c3: int, suji_mult: float = 1.0,
    makuri_bias: float = 1.0, rough_water: bool = False,
    strong_2c: bool = False, wind_wave_2sashi: bool = False,
) -> float:
    base = 1.0
    if c1 == 1:
        if c2 in (2, 3):
            base *= 1.09
        if c3 in (2, 3, 4):
            base *= 1.04
        if rough_water and c3 in (5, 6):
            base *= 1.08
    elif c1 == 2:
        if c2 == 1:
            if strong_2c and wind_wave_2sashi:
                base *= 1.24
            elif strong_2c:
                base *= 1.18
            else:
                base *= 1.13
        elif c2 == 3:
            base *= 1.05
    elif c1 == 3:
        if c2 in (1, 4):
            base *= 1.10 * (1.0 + (makuri_bias - 1.0) * 0.4)
        elif c2 == 2:
            base *= 0.93
        if c3 in (4, 5):
            base *= 1.04
    elif c1 == 4:
        if c2 in (1, 5):
            base *= 1.12 * (1.0 + (makuri_bias - 1.0) * 0.5)
        elif c2 in (2, 3):
            base *= 0.91
        if c3 in (1, 5, 6):
            base *= 1.07
    elif c1 == 5:
        if c2 in (1, 6):
            base *= 1.15
        if c3 in (1, 6):
            base *= 1.10
    elif c1 == 6:
        if c2 in (1, 5):
            base *= 1.10

    if rough_water and c3 in (5, 6):
        base *= 1.05

    return max(0.72, 1.0 + (base - 1.0) * suji_mult)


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
        "wind_speed": wind_speed, "wave_height": wave_height,
        "air_temp": air_temp, "water_temp": water_temp, "wind_dir": wind_dir,
    }


def score_boats(
    data: dict, boaters_picks: list = None, weights: dict = None, orig_exhibit: dict = None,
) -> tuple:
    boaters_picks = boaters_picks or []
    w = sanitize_weights(weights)
    orig_clean = normalize_orig_exhibit(orig_exhibit)
    orig_tags = evaluate_orig_exhibit_tags(orig_clean)

    boats = data["boats"]
    place = data.get("place", "")
    profile = PLACE_PROFILES.get(
        place,
        {"water": "汽水", "in_base": 20.5, "wind_vuln": 1.0, "makuri_bias": 1.0, "note": ""},
    )

    water_type = profile["water"]
    wind_vuln = profile["wind_vuln"]
    makuri_bias = profile["makuri_bias"]
    in_base = profile["in_base"] * w["in_strength_mult"]

    ex_times = [b["exhibit_time"] for b in boats if b.get("exhibit_time") is not None]
    avg_ex = sum(ex_times) / len(ex_times) if ex_times else None
    best_ex = min(ex_times) if ex_times else None

    weight_vals = [b["weight"] for b in boats if b.get("weight") is not None]
    avg_weight = sum(weight_vals) / len(weight_vals) if weight_vals else None

    def _orig_avg(field):
        vals = [d[field] for d in orig_clean.values() if d.get(field) is not None]
        return (sum(vals) / len(vals)) if len(vals) >= 2 else None

    avg_isshu = _orig_avg("isshu")
    avg_mawari = _orig_avg("mawari")
    avg_chokusen = _orig_avg("chokusen")

    wm = extract_weather_metrics(data.get("weather", {}))
    wind_speed = wm["wind_speed"]
    wave_height = wm["wave_height"]
    air_temp = wm["air_temp"]
    wind_dir = wm["wind_dir"]
    w_mult = w["weather_mult"]
    rough_water = (wind_speed >= 5.0) or (wave_height >= 5.0)

    notes = []
    if profile["note"]:
        notes.append(f"水面特性（{place}・{water_type}）：{profile['note']}")

    if wind_speed >= 5.0:
        dir_txt = f"・{wind_dir}" if wind_dir else ""
        notes.append(f"強風注意（風速 {wind_speed:.0f}m{dir_txt}）：イン信頼度ダウン・センター＆外枠ヒモ警戒")
    elif wind_speed >= 3.0 and wind_dir == "向かい風系":
        notes.append(f"向かい風（{wind_speed:.0f}m）：まくり決まりやすく3〜4コース警戒")
    elif wind_speed >= 3.0 and wind_dir == "追い風系":
        notes.append(f"追い風（{wind_speed:.0f}m）：イン先行＆2コース差しが効きやすい水面")

    if wave_height >= 5.0:
        notes.append(f"高波警戒（波高 {wave_height:.0f}cm）：荒れ水面につきA1・地元巧者＆安定体重を重視")

    temp_motor_boost = 1.0
    if air_temp is not None:
        if air_temp <= 14.0:
            temp_motor_boost = 1.0 + 0.14 * w_mult
            notes.append(f"低温水面（気温 {air_temp:.1f}℃）：モーター出力UP→機力・展示タイム重視")
        elif air_temp >= 28.0:
            temp_motor_boost = 1.0 + 0.10 * w_mult
            notes.append(f"高温水面（気温 {air_temp:.1f}℃）：全体的に出足低下→上位モーターの差が出やすい")

    course_to_boat = {}
    for b in boats:
        c = b.get("st_course") or b["boat"]
        course_to_boat[c] = b

    wall_weak = False
    c2_boat = course_to_boat.get(2)
    if c2_boat:
        c2_st = c2_boat.get("st_avg") if c2_boat.get("st_avg") is not None else 0.17
        c2_ex_st, _, c2_is_l = parse_st_exhibit(c2_boat.get("st_exhibit", ""))
        c2_f = str(c2_boat.get("F", ""))
        if ("F1" in c2_f or "F2" in c2_f) or c2_st >= 0.185 or c2_is_l or (c2_ex_st is not None and c2_ex_st >= 0.21):
            wall_weak = True

    makuri_attackers = set()
    for atk_c in (3, 4):
        ab = course_to_boat.get(atk_c)
        if not ab:
            continue
        ab_st = ab.get("st_avg") if ab.get("st_avg") is not None else 0.17
        ab_ex_st, ab_is_f, _ = parse_st_exhibit(ab.get("st_exhibit", ""))
        ab_ex = ab.get("exhibit_time")
        ab_tilt = ab.get("tilt") or 0.0
        fast_ex = (ab_ex is not None and avg_ex is not None and (avg_ex - ab_ex) >= 0.04)
        fast_st = (ab_st <= 0.15) or (ab_ex_st is not None and ab_ex_st <= 0.10) or ab_is_f

        ab_orig = orig_clean.get(ab["boat"], {})
        fast_chokusen = (
            ab_orig.get("chokusen") is not None
            and avg_chokusen is not None
            and (avg_chokusen - ab_orig["chokusen"]) >= 0.06
        )

        if (wall_weak and (fast_ex or fast_st or fast_chokusen or ab_tilt >= 0.5)) or (fast_ex and fast_st) or (fast_chokusen and fast_st):
            makuri_attackers.add(ab["boat"])

    if wall_weak and makuri_attackers:
        atk_txt = "・".join(f"{n}号艇" for n in sorted(makuri_attackers))
        notes.append(f"🔥 壁うす＆まくり警戒：2コース壁薄め→{atk_txt}の一撃＆外連動に注意")

    if orig_clean:
        orig_highlights = []
        for b_no, tinfo in orig_tags.items():
            if tinfo["is_best_isshu"]:
                orig_highlights.append(f"{b_no}号艇が1周最速({tinfo['isshu']:.2f})")
            if tinfo["is_best_chokusen"]:
                orig_highlights.append(f"{b_no}号艇が直線最速({tinfo['chokusen']:.2f})")
            if tinfo["is_best_mawari"]:
                orig_highlights.append(f"{b_no}号艇が回り足最速({tinfo['mawari']:.2f})")
        if orig_highlights:
            notes.append("📸 オリジナル展示反映：" + " ／ ".join(orig_highlights[:3]))

    # 企画レース・優勝戦・準優などのグレード自動認識
    race_title_str = str(data.get("title", ""))
    home_branch = PLACE_BRANCHES.get(place, "")
    tricky_places = {"江戸川", "戸田", "びわこ", "鳴門", "福岡", "平和島"}
    c1_boat = course_to_boat.get(1)
    other_a1 = sum(1 for c_k, b_v in course_to_boat.items() if c_k != 1 and b_v.get("class") == "A1")
    is_kikaku_in = (
        c1_boat is not None
        and c1_boat.get("class") == "A1"
        and other_a1 == 0
        and any(kw in race_title_str for kw in ("企画", "進入固定", "モーニング", "朝", "昼", "シード", "ウイン", "ランチ", "サンライズ"))
    )
    is_top_grade = any(kw in race_title_str for kw in ("優勝戦", "準優勝", "ドリーム", "選抜", "SG", "ＳＧ", "G1", "Ｇ１", "ＧⅠ"))
    if is_kikaku_in:
        notes.append("🏆 企画・格上イン番組：1コースA1単独構成につきイン信頼度UP")
    elif is_top_grade:
        notes.append("👑 優勝・準優・格上戦：イン基本＆実力・リズム重視")

    results = []
    place_bonus_map = {}

    for b in boats:
        boat_num = b["boat"]
        course = b.get("st_course") or boat_num

        if b.get("st_course") and b["st_course"] != boat_num:
            notes.append(f"進入変化：{boat_num}号艇が {course}コース進入（展示）")

        if course == 1:
            course_score = in_base
            if is_kikaku_in:
                course_score += 1.5 * w["in_strength_mult"]
            elif is_top_grade:
                course_score += 1.0 * w["in_strength_mult"]
            if wind_speed >= 5.0:
                course_score -= 2.6 * wind_vuln * w_mult
            if wind_speed >= 3.0 and wind_dir == "向かい風系":
                course_score -= 1.5 * wind_vuln * w_mult
            elif wind_speed >= 3.0 and wind_dir == "追い風系":
                course_score += 1.0 * (2.0 - wind_vuln * 0.5) * w_mult
            if wave_height >= 5.0:
                course_score -= 1.8 * wind_vuln * w_mult
            if wall_weak and makuri_attackers:
                course_score -= 1.8 * w["st_mult"]
        else:
            course_score = OUTER_COURSE_BASE.get(course, 0.5)
            if course in (3, 4):
                course_score *= makuri_bias
            if wind_speed >= 5.0 and course in (3, 4):
                course_score += 1.6 * wind_vuln * w_mult
            if wind_speed >= 3.0 and wind_dir == "向かい風系" and course in (3, 4):
                course_score += 1.3 * wind_vuln * w_mult
            elif wind_speed >= 3.0 and wind_dir == "追い風系" and course == 2:
                course_score += 1.2 * w_mult
            if wave_height >= 5.0 and course in (2, 3, 4):
                course_score += 0.8 * wind_vuln * w_mult
            if boat_num in makuri_attackers:
                course_score += 1.9 * w["st_mult"]

        nat_win = b.get("nat_win") if b.get("nat_win") is not None else 5.0
        loc_win = b.get("loc_win") if b.get("loc_win") is not None else nat_win
        if loc_win == 0.0:
            loc_win = nat_win
        nat_2ren = b.get("nat_2ren") if b.get("nat_2ren") is not None else 33.0
        loc_2ren = b.get("loc_2ren") if b.get("loc_2ren") is not None else nat_2ren
        if loc_2ren == 0.0:
            loc_2ren = nat_2ren

        class_bonus = {"A1": 3.2, "A2": 1.4, "B1": 0.0, "B2": -2.5}.get(b.get("class", ""), 0.0)
        ren2_score = ((nat_2ren - 33.0) * 0.05 + (loc_2ren - 33.0) * 0.025)
        skill_score = (nat_win * 3.5 + loc_win * 1.3 + class_bonus + ren2_score) * w["skill_mult"]

        if wave_height >= 5.0:
            if b.get("class") == "A1":
                skill_score += 1.3 * w_mult
            if loc_win >= nat_win + 0.4:
                skill_score += 1.0 * w_mult

        ren2_blend = nat_2ren * 0.7 + loc_2ren * 0.3
        place_mult = max(0.86, min(1.18, 1.0 + (ren2_blend - 34.0) * 0.0055))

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
            ex_score += 1.3 * w["motor_mult"]
            notes.append(f"チルト跳ね：{boat_num}号艇（{tilt:+.1f}）まくり警戒")

        parts = b.get("parts", "")
        if parts and parts not in ("なし", "-"):
            has_major_parts = any(kw in parts for kw in MAJOR_PARTS_KEYWORDS)
            if has_major_parts and ex_t is not None and avg_ex is not None:
                if (avg_ex - ex_t) >= 0.02:
                    ex_score += 1.6 * w["motor_mult"]
                    notes.append(f"🔧 整備ハマり上昇気配：{boat_num}号艇（{parts}＆展示良好）")
                elif (ex_t - avg_ex) >= 0.05:
                    ex_score -= 0.8 * w["motor_mult"]
                    notes.append(f"部品交換あり：{boat_num}号艇（{parts}・展示やや重め）")
                else:
                    notes.append(f"部品交換あり：{boat_num}号艇（{parts}）")
            else:
                notes.append(f"部品交換あり：{boat_num}号艇（{parts}）")

        orig_score = 0.0
        ob = orig_clean.get(boat_num)
        if ob:
            vi = ob.get("isshu")
            vm = ob.get("mawari")
            vc = ob.get("chokusen")

            if vi is not None and avg_isshu is not None:
                orig_score += max(-4.5, min(4.5, (avg_isshu - vi) * 14.0))

            if vm is not None and avg_mawari is not None:
                mawari_coef = 1.18 if course in (1, 2) else 1.0
                orig_score += max(-3.5, min(3.5, (avg_mawari - vm) * 28.0 * mawari_coef))
                place_mult *= max(0.92, min(1.12, 1.0 + (avg_mawari - vm) * 0.65))

            if vc is not None and avg_chokusen is not None:
                choku_coef = 1.22 if course in (3, 4) else 1.0
                orig_score += max(-3.5, min(3.5, (avg_chokusen - vc) * 28.0 * choku_coef))

            orig_score *= w["motor_mult"]

        place_bonus_map[boat_num] = place_mult

        weight_score = 0.0
        wt = b.get("weight")
        if wt is not None and avg_weight is not None:
            diff_w = avg_weight - wt
            if rough_water:
                weight_score = max(-1.5, min(1.5, -diff_w * 0.20 * w["weight_mult"]))
            elif water_type == "淡水":
                weight_score = max(-2.4, min(2.4, diff_w * 0.45 * w["weight_mult"]))
                if diff_w >= 3.0:
                    notes.append(f"淡水×軽量アドバンテージ：{boat_num}号艇（{wt:.1f}kg / 平均比-{diff_w:.1f}kg）")
            else:
                weight_score = max(-1.6, min(1.6, diff_w * 0.25 * w["weight_mult"]))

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

        boaters_bonus = 0.0
        if boat_num in boaters_picks:
            rank = boaters_picks.index(boat_num)
            boaters_bonus = [6.0, 3.8, 2.2, 1.2, 0.8, 0.4][min(rank, 5)]

        # 地元支部（ホーム水面）＆今節成績（直近着順リズム）の130%補正
        is_local = bool(home_branch and b.get("branch") == home_branch)
        local_bonus = 0.0
        if is_local:
            local_bonus = (1.6 if (rough_water or place in tricky_places) else 0.9) * w["skill_mult"]

        s_res = b.get("series_results") or []
        series_bonus = 0.0
        if len(s_res) >= 2:
            avg_fin = sum(s_res) / len(s_res)
            wins_in_series = sum(1 for x in s_res if x == 1)
            if avg_fin <= 2.0 or wins_in_series >= 2:
                series_bonus = 1.7 * w["skill_mult"]
                place_bonus_map[boat_num] = min(1.22, place_bonus_map.get(boat_num, 1.0) * 1.05)
                fin_str = "-".join(str(x) for x in s_res[-4:])
                notes.append(f"🔥 今節絶好調：{boat_num}号艇 {b['name']}（直近 {fin_str}着）")
            elif avg_fin <= 2.7:
                series_bonus = 0.85 * w["skill_mult"]
            elif len(s_res) >= 3 and avg_fin >= 4.7:
                series_bonus = -1.1 * w["skill_mult"]

        total = (
            course_score + skill_score + motor_score + ex_score
            + orig_score + weight_score + st_score + boaters_bonus
            + local_bonus + series_bonus
        )
        results.append({
            "boat": boat_num, "name": b["name"], "class": b["class"],
            "course": course, "motor": motor_2ren, "weight": wt,
            "ex_time": ex_t, "orig_label": orig_tags.get(boat_num, {}).get("label", ""),
            "orig_bonus": round(orig_score, 2), "score": round(total, 2),
            "boaters_boost": boaters_bonus,
            "is_local": is_local, "series_results": s_res,
        })

    # 2027-01-01 下関11R・蒲郡10R/11Rの学び反映：2コース実力者の差し一閃補正＆内〜中枠バランス
    strong_2c = False
    wind_wave_2sashi = (wind_speed >= 3.0 or wave_height >= 3.0)
    b_by_num = {b["boat"]: b for b in boats}
    for r in results:
        if r["course"] == 2:
            raw_b = b_by_num.get(r["boat"], {})
            nat_w = parse_float(raw_b.get("nat_win"), 0.0) or 0.0
            if r["class"] == "A1" or nat_w >= 6.20:
                strong_2c = True
                if wind_wave_2sashi:
                    r["score"] = round(r["score"] + 1.4 * w["in_strength_mult"], 2)
                    notes.append(f"🎯 2コース実力者の差し一閃（2-1-軸）警戒：{r['boat']}号艇 {r['name']}")
            # イン逃げ時の2コース差し残し（2着・3着）を過小評価しすぎない下支え
            place_bonus_map[r["boat"]] = max(place_bonus_map.get(r["boat"], 1.0), 1.04)
        elif r["course"] == 3:
            # センター3コースの王道2着（1-3-流し）を買い目ゼロにしない下支え
            place_bonus_map[r["boat"]] = max(place_bonus_map.get(r["boat"], 1.0), 1.03)

    temperature = w["temperature"]
    max_s = max(r["score"] for r in results)
    win_weights = {r["boat"]: math.exp((r["score"] - max_s) / temperature) for r in results}
    sum_w = sum(win_weights.values())
    for r in results:
        r["win_prob"] = win_weights[r["boat"]] / sum_w

    place_weights = {
        r["boat"]: win_weights[r["boat"]] * place_bonus_map.get(r["boat"], 1.0)
        for r in results
    }

    boat_to_course = {r["boat"]: r["course"] for r in results}
    trifecta_probs = {}
    boats_list = [r["boat"] for r in results]

    for b1 in boats_list:
        p1 = win_weights[b1] / sum_w
        rem1 = max(sum(place_weights[x] for x in boats_list if x != b1), 1e-9)
        c1 = boat_to_course[b1]
        raw_pairs = {}
        for b2 in boats_list:
            if b2 == b1:
                continue
            p2 = place_weights[b2] / rem1
            rem2 = max(rem1 - place_weights[b2], 1e-9)
            c2 = boat_to_course[b2]
            for b3 in boats_list:
                if b3 == b1 or b3 == b2:
                    continue
                p3 = place_weights[b3] / rem2
                c3 = boat_to_course[b3]
                raw_pairs[(b2, b3)] = p2 * p3 * suji_factor(
                    c1, c2, c3, suji_mult=w["suji_mult"],
                    makuri_bias=makuri_bias, rough_water=rough_water,
                    strong_2c=strong_2c, wind_wave_2sashi=wind_wave_2sashi,
                )
        pair_sum = max(sum(raw_pairs.values()), 1e-9)
        for (b2, b3), val in raw_pairs.items():
            trifecta_probs[(b1, b2, b3)] = p1 * (val / pair_sum)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results, trifecta_probs, notes


def analyze_market_distortion(trifecta_probs: dict, odds_map: dict) -> dict:
    if not odds_map:
        return {"ev_picks": [], "overbet_traps": [], "detail_map": {}, "has_odds": False}

    valid_odds = {c: o for c, o in odds_map.items() if o and o > 0}
    inv_sum = sum(1.0 / o for o in valid_odds.values())
    if inv_sum <= 0:
        return {"ev_picks": [], "overbet_traps": [], "detail_map": {}, "has_odds": False}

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
            "comb": comb, "prob": prob, "odd": odd, "market_prob": market_prob,
            "ev": ev, "edge": edge, "value_ratio": value_ratio, "tag": tag,
        }
        detail_map[comb] = info

        if prob >= 0.03 and ev >= 1.10:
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


def evaluate_race(
    date: str, jcd: str, place: str, race: int, bet_unit: int = 100, weights: dict = None,
) -> dict:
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
        "race": race, "finished": True, "title": data.get("title", ""),
        "trifecta": res_info["trifecta"],
        "top_bets": top_bets, "top_cost": top_cost, "top_return": top_return, "top_hit": top_hit,
        "ev_bets": ev_bets, "ev_cost": ev_cost, "ev_return": ev_return, "ev_hit": ev_hit,
        "raw_record": {
            "race": race, "data": data, "odds_map": odds_map, "trifecta": res_info["trifecta"],
        },
    }


def _evaluate_weights_on_records(race_records: list, w: dict, bet_unit: int = 100) -> dict:
    total = len(race_records)
    if total == 0:
        return {
            "objective": -999.0, "avg_log_prob": 0.0, "ev_roi": 0.0,
            "ev_hits": 0, "ev_bet_races": 0, "top_roi": 0.0, "top_hits": 0, "total_races": 0,
        }

    log_prob_sum = 0.0
    ev_cost = ev_return = ev_hits = ev_bet_races = 0
    top_cost = top_return = top_hits = 0

    for rec in race_records:
        data = rec["data"]
        odds_map = rec["odds_map"]
        winning_map = dict(rec["trifecta"])
        win_combos = list(winning_map.keys())
        win_first_boats = {c[0] for c in win_combos}

        ranked, trifecta_probs, _ = score_boats(data, [], weights=w)
        win_prob_map = {r["boat"]: r["win_prob"] for r in ranked}

        p_first = sum(win_prob_map.get(b, 0.0) for b in win_first_boats)
        p_tri = sum(trifecta_probs.get(c, 0.0) for c in win_combos)
        log_prob_sum += 0.55 * math.log(max(p_first, 1e-4)) + 0.45 * math.log(max(p_tri, 1e-5))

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

    reg = 0.0
    for k in ("in_strength_mult", "skill_mult", "motor_mult", "st_mult", "weather_mult", "weight_mult", "suji_mult"):
        reg += (w[k] - DEFAULT_WEIGHTS[k]) ** 2
    reg += ((w["temperature"] - DEFAULT_WEIGHTS["temperature"]) / 6.0) ** 2

    roi_bonus = (min(ev_roi, 250.0) / 100.0) * 0.10 + (min(top_roi, 200.0) / 100.0) * 0.08
    objective = avg_log_prob + roi_bonus - 0.18 * reg

    return {
        "objective": round(objective, 4), "avg_log_prob": round(avg_log_prob, 4),
        "ev_roi": round(ev_roi, 1), "ev_hits": ev_hits, "ev_bet_races": ev_bet_races,
        "top_roi": round(top_roi, 1), "top_hits": top_hits, "total_races": total,
    }


def train_weights_from_races(race_records: list, current_weights: dict = None) -> dict:
    base_w = sanitize_weights(current_weights)
    before_metrics = _evaluate_weights_on_records(race_records, base_w)

    if not race_records:
        return {
            "improved": False, "before": before_metrics, "after": before_metrics,
            "new_weights": base_w, "changes": ["学習対象の終了レースがありません。"],
        }

    best_w = copy.deepcopy(base_w)
    best_metrics = copy.deepcopy(before_metrics)

    step_schedules = [
        {
            "in_strength_mult": 0.08, "skill_mult": 0.08, "motor_mult": 0.10, "st_mult": 0.10,
            "weather_mult": 0.12, "weight_mult": 0.15, "suji_mult": 0.12, "temperature": 1.0,
        },
        {
            "in_strength_mult": 0.04, "skill_mult": 0.04, "motor_mult": 0.05, "st_mult": 0.05,
            "weather_mult": 0.06, "weight_mult": 0.08, "suji_mult": 0.06, "temperature": 0.5,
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

    jst = datetime.timezone(datetime.timedelta(hours=9))
    now_str = datetime.datetime.now(jst).strftime("%Y/%m/%d %H:%M")
    best_w["trained_races"] = base_w.get("trained_races", 0) + len(race_records)
    best_w["last_updated"] = now_str
    hist = list(base_w.get("history", []))
    hist.append({
        "time": now_str, "races": len(race_records),
        "before_ev_roi": before_metrics["ev_roi"], "after_ev_roi": best_metrics["ev_roi"],
        "before_top_roi": before_metrics["top_roi"], "after_top_roi": best_metrics["top_roi"],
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
        "improved": improved, "before": before_metrics, "after": best_metrics,
        "new_weights": best_w, "changes": changes,
    }


def load_selection_profile(filepath: str = SELECTION_PROFILE_FILE) -> dict:
    """毎日自動学習で更新される厳選プロファイルを読み込む（v2：オッズ帯・前後半・直近7日トレンド対応）"""
    base = copy.deepcopy(DEFAULT_SELECTION_PROFILE)
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                for k in ("version", "updated_at", "trained_races", "global_top6_hit_rate", "global_non_torigami_rate", "global_top6_roi"):
                    if k in raw:
                        base[k] = raw[k]
                if isinstance(raw.get("pattern_bonuses"), dict):
                    for pk, pv in raw["pattern_bonuses"].items():
                        if pk in base["pattern_bonuses"]:
                            try:
                                base["pattern_bonuses"][pk] = round(float(pv), 2)
                            except Exception:
                                pass
                if isinstance(raw.get("fav_odds_bands"), dict):
                    for bk, bv in raw["fav_odds_bands"].items():
                        if bk in base["fav_odds_bands"] and isinstance(bv, dict):
                            base["fav_odds_bands"][bk].update(bv)
                if isinstance(raw.get("recent_7d"), dict):
                    base["recent_7d"].update(raw["recent_7d"])
                if isinstance(raw.get("venues"), dict):
                    base["venues"] = raw["venues"]
        except Exception:
            pass
    return base


def save_selection_profile(profile: dict, filepath: str = SELECTION_PROFILE_FILE) -> bool:
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def build_smart_top6(data: dict, ranked: list, trifecta_probs: dict, odds_map: dict = None) -> list:
    """反省ルールを反映した『6点フォーカス』を生成（2コース実力差し頭＆3号艇バランス維持）"""
    if not trifecta_probs:
        return []
    sorted_all = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)
    top6 = [c for c, _ in sorted_all[:6]]
    if len(top6) < 6:
        return top6

    boats = data.get("boats", [])
    course_to_boat = {(b.get("st_course") or b["boat"]): b for b in boats}
    c1 = course_to_boat.get(1)
    c2 = course_to_boat.get(2)
    c3 = course_to_boat.get(3)

    if c1 and c2:
        c2_nat = parse_float(c2.get("nat_win"), 0.0) or 0.0
        c2_mot = parse_float(c2.get("motor_2ren"), 0.0) or 0.0
        c2_strong = (c2.get("class") == "A1") or (c2_nat >= 6.20) or (c2_mot >= 38.0)
        b1_no, b2_no = c1["boat"], c2["boat"]
        has_sashi2 = any(c[0] == b2_no and c[1] == b1_no for c in top6)
        if c2_strong and not has_sashi2:
            sashi_cands = [(c, p) for c, p in sorted_all if c[0] == b2_no and c[1] == b1_no and p >= 0.015]
            if sashi_cands:
                top6[-1] = sashi_cands[0][0]

    if c1 and c3:
        b1_no, b3_no = c1["boat"], c3["boat"]
        c3_nat = parse_float(c3.get("nat_win"), 0.0) or 0.0
        in_heavy = sum(1 for c in top6 if c[0] == b1_no) >= 4
        has_3 = any(b3_no in (c[1], c[2]) for c in top6)
        if in_heavy and not has_3 and c3_nat >= 4.8:
            c3_cands = [
                (c, p) for c, p in sorted_all
                if c[0] == b1_no and b3_no in (c[1], c[2]) and c not in top6 and p >= 0.02
            ]
            if c3_cands:
                top6[-1] = c3_cands[0][0]

    return top6


def score_race_for_selection(
    data: dict,
    ranked: list,
    trifecta_probs: dict,
    odds_map: dict = None,
    danger: dict = None,
    selection_profile: dict = None,
) -> dict:
    """
    135%版・厳選TOP10＆会場別最大5R選別エンジン（毎日自動学習プロファイル連動）。
    ① 安定板・1200mのシビア減点（強い2コース差し根拠がなければ除外寄り）
    ② 6点バランス枠 vs 4点鉄板枠の2軸自動切替（堅い好番組を4点資金配分で拾う）
    ③ モーター2連率 × 今節着順・展示タイムの連動チェック（見かけ倒しを除外）
    ④ 1番人気オッズ帯学習・前後半(1-6R/7-12R)学習・直近7日決まり手トレンド連動
    """
    prof = selection_profile or load_selection_profile()
    pb = prof.get("pattern_bonuses", DEFAULT_SELECTION_PROFILE["pattern_bonuses"])
    place = data.get("place", "")
    race_no = int(data.get("race", 1) or 1)
    boats = data.get("boats", [])
    weather = data.get("weather") or {}
    odds_map = odds_map or {}

    top6 = build_smart_top6(data, ranked, trifecta_probs, odds_map)
    top4 = top6[:4]
    top6_prob = sum(trifecta_probs.get(c, 0.0) for c in top6)
    top4_prob = sum(trifecta_probs.get(c, 0.0) for c in top4)

    course_to_boat = {(b.get("st_course") or b["boat"]): b for b in boats}
    c1 = course_to_boat.get(1)
    c2 = course_to_boat.get(2)

    wm = extract_weather_metrics(weather)
    wind_speed = wm["wind_speed"]
    wave_height = wm["wave_height"]
    title_s = str(data.get("title", ""))

    # ① 安定板・1200m検知
    is_stabilizer = (
        bool(weather.get("安定板"))
        or bool(weather.get("周回短縮"))
        or ("安定板" in title_s)
        or ("1200m" in title_s)
    )

    a1_cnt = sum(1 for b in boats if b.get("class") == "A1")
    b_cnt = sum(1 for b in boats if b.get("class") in ("B1", "B2"))
    f_boats = [b["boat"] for b in boats if "F1" in str(b.get("F", "")) or "F2" in str(b.get("F", ""))]
    f2_in = bool(c1 and "F2" in str(c1.get("F", "")))
    f1_in = bool(c1 and "F1" in str(c1.get("F", "")))

    is_red = bool(danger and danger.get("level") == "RED")
    is_yellow = bool(danger and danger.get("level") == "YELLOW")
    is_b_chaos = (a1_cnt == 0 and b_cnt >= 5)

    p1 = ranked[0]["win_prob"] if ranked else 0.0
    p2 = ranked[1]["win_prob"] if len(ranked) > 1 else 0.0

    # 2コース実力者の有無
    c2_nat = parse_float(c2.get("nat_win"), 0.0) if c2 else 0.0
    c2_mot = parse_float(c2.get("motor_2ren"), 33.0) if c2 else 33.0
    has_strong_2c = bool(c2 and (c2.get("class") == "A1" or c2_nat >= 6.20 or c2_mot >= 40.0))

    # オッズ解析・1番人気オッズ帯・6点 vs 4点鉄板枠の自動判定
    dist = analyze_market_distortion(trifecta_probs, odds_map) if odds_map else {"ev_picks": [], "overbet_traps": [], "detail_map": {}, "has_odds": False}
    ev_picks = dist.get("ev_picks", [])
    max_ev = max((x[3] for x in ev_picks), default=0.0)

    valid_all_odds = [o for o in odds_map.values() if o and o > 0]
    fav1_odds = min(valid_all_odds) if valid_all_odds else None

    top6_odds = [odds_map[c] for c in top6 if c in odds_map and odds_map[c] and odds_map[c] > 0]
    top4_odds = [odds_map[c] for c in top4 if c in odds_map and odds_map[c] and odds_map[c] > 0]
    est_min_odds = min(top6_odds) if top6_odds else None
    est_avg_odds = (sum(top6_odds) / len(top6_odds)) if top6_odds else None
    non_torigami_cnt = sum(1 for o in top6_odds if o >= 6.0)

    pick_mode = "6点バランス枠"
    recommended_combos = top6
    rec_prob = top6_prob

    if not top6_odds:
        torigami_status = "PRE_ODDS"
    elif est_min_odds >= 6.2:
        torigami_status = "OK"
    elif non_torigami_cnt >= 4 and (est_avg_odds or 0.0) >= 8.5:
        torigami_status = "CAUTION"
    else:
        # ② 6点だとガミる堅い番組 → 4点鉄板枠でガミり回避できるかチェック！
        t4_min = min(top4_odds) if top4_odds else 0.0
        t4_avg = (sum(top4_odds) / len(top4_odds)) if top4_odds else 0.0
        if (not is_red) and (not is_yellow) and (not is_stabilizer) and p1 >= 0.48 and top4_prob >= 0.36 and t4_min >= 4.2 and t4_avg >= 5.8:
            pick_mode = "4点鉄板枠"
            recommended_combos = top4
            rec_prob = top4_prob
            est_min_odds = t4_min
            est_avg_odds = t4_avg
            torigami_status = "OK_4PT"
        else:
            torigami_status = "TRAP"

    # スコア計算（0〜100スケール）
    score = 34.0
    reasons = []

    # 1) 推奨買い目の的中見込み
    score += min(28.0, top6_prob * 62.0)

    # 2) 1着候補の抜けた信頼度
    if p1 >= 0.45:
        score += 7.0
    elif p1 >= 0.34:
        score += 4.0
    elif p1 < 0.25 and (p1 - p2) < 0.04:
        score -= 10.0

    # 3) 好機イン・A1イン（③モーター×今節着順・展示タイム連動チェック）
    ex_vals = [b["exhibit_time"] for b in boats if b.get("exhibit_time") is not None]
    avg_ex = (sum(ex_vals) / len(ex_vals)) if ex_vals else None

    def _is_real_motor_live(b_obj: dict) -> bool:
        if not b_obj:
            return False
        m_v = parse_float(b_obj.get("motor_2ren"), 33.0) or 33.0
        if m_v < 37.5:
            return False
        s_res = b_obj.get("series_results") or []
        ex_t = b_obj.get("exhibit_time")
        good_series = bool(len(s_res) >= 2 and (sum(s_res) / len(s_res)) <= 2.8)
        bad_series = bool(len(s_res) >= 2 and (sum(s_res) / len(s_res)) >= 4.2)
        good_ex = bool(ex_t is not None and avg_ex is not None and (avg_ex - ex_t) >= 0.02)
        bad_ex = bool(ex_t is not None and avg_ex is not None and (ex_t - avg_ex) >= 0.04)
        if bad_series or bad_ex:
            return False
        # 今節成績か展示のどちらかが裏付けている（どちらも未取得なら数字を軽く信じる）
        return good_series or good_ex or (not s_res and ex_t is None)

    if c1 and c1.get("class") == "A1" and not f2_in:
        score += float(pb.get("in_a1_bonus", 8.0))
        if _is_real_motor_live(c1):
            score += 2.5
            reasons.append("実足◎A1イン")
        else:
            reasons.append("A1イン軸")

    # 4) 2コース実力者の差し頭妙味
    if has_strong_2c:
        sashi_add = float(pb.get("sashi2_bonus", 7.5))
        if f1_in:
            sashi_add += 2.5
        if _is_real_motor_live(c2):
            sashi_add += 2.0
        score += sashi_add
        reasons.append("2差し頭妙味")

    # 5) ③モーター×今節・展示が噛み合った実足機力差のみ加点
    live_motor_boats = [b for b in boats if _is_real_motor_live(b)]
    mots = [parse_float(b.get("motor_2ren"), 33.0) or 33.0 for b in boats]
    if live_motor_boats and mots and (max(mots) - min(mots)) >= 14.0:
        score += float(pb.get("motor_gap_bonus", 6.0))
        if len(reasons) < 3:
            reasons.append("機力×今節◎")

    # 6) 期待値お宝 & ガミり回避ボーナス/ペナルティ
    if torigami_status == "OK":
        score += 9.0
        reasons.append("6点ガミり回避OK")
    elif torigami_status == "OK_4PT":
        score += 8.0
        reasons.append("4点鉄板・ガミり回避")
    elif torigami_status == "CAUTION":
        score += 2.0
    elif torigami_status == "TRAP":
        score -= float(pb.get("torigami_penalty", 18.0))

    if max_ev >= 1.35:
        score += 10.0
        if len(reasons) < 3:
            reasons.append(f"高期待値 EV{max_ev:.2f}")
    elif max_ev >= 1.15:
        score += 5.5
        if len(reasons) < 3:
            reasons.append(f"期待値◎ EV{max_ev:.2f}")

    # 7) ④-A 毎日学習：1番人気オッズ帯ボーナス
    fav_band_key = ""
    fav_band_bonus = 0.0
    if fav1_odds is not None:
        fav_band_key = "low" if fav1_odds < 7.0 else ("mid" if fav1_odds < 12.0 else "high")
        fb_info = (prof.get("fav_odds_bands") or {}).get(fav_band_key)
        if isinstance(fb_info, dict) and fb_info.get("races", 0) >= 12:
            fav_band_bonus = max(-6.0, min(7.0, float(fb_info.get("bonus", 0.0))))
            score += fav_band_bonus
            if fav_band_bonus >= 3.0 and len(reasons) < 3:
                reasons.append("得意オッズ帯◎")

    # 8) ④-B 毎日学習：会場相性 ＋ 前半(1-6R)/後半(7-12R)得意ゾーン
    v_info = (prof.get("venues") or {}).get(place)
    venue_bonus = 0.0
    half_bonus = 0.0
    if isinstance(v_info, dict) and v_info.get("races", 0) >= 6:
        venue_bonus = max(-8.0, min(10.0, float(v_info.get("venue_bonus", 0.0))))
        score += venue_bonus
        h_key = "first_half_bonus" if race_no <= 6 else "second_half_bonus"
        half_bonus = max(-5.0, min(6.0, float(v_info.get(h_key, 0.0))))
        score += half_bonus
        if half_bonus >= 2.5 and len(reasons) < 3:
            reasons.append("前半得意◎" if race_no <= 6 else "後半得意◎")
        elif venue_bonus >= 3.5 and len(reasons) < 3:
            reasons.append(f"学習相性◎({place})")

    # 9) ④-C 毎日学習：直近7日間の決まり手トレンド連動
    r7_v = ((prof.get("recent_7d") or {}).get("venues") or {}).get(place)
    recent_bonus = 0.0
    trend_tag = ""
    if isinstance(r7_v, dict) and r7_v.get("races", 0) >= 5:
        recent_bonus = max(-4.0, min(5.0, float(r7_v.get("recent_bonus", 0.0))))
        score += recent_bonus
        trend_tag = r7_v.get("trend_tag", "")
        if trend_tag and len(reasons) < 3:
            reasons.append(trend_tag)

    # 10) ①安定板・荒天・リスク減点（2027-01-02 浜名湖12R 4万舟の学び反映）
    if is_stabilizer:
        if has_strong_2c and not is_yellow:
            score -= 6.0
            if len(reasons) < 3:
                reasons.append("安定板・2差し警戒")
        else:
            score -= 14.0
    if is_yellow:
        score -= 7.0
    if wind_speed >= 6.0 or wave_height >= 6.0:
        score -= 12.0
    if len(f_boats) >= 3:
        score -= float(pb.get("f_risk_penalty", 14.0)) * 0.65
    if f2_in:
        score -= float(pb.get("f_risk_penalty", 14.0))

    # 11) 選抜・準優・優勝戦・企画番組の安定度加点（安定板なし時のみ）
    if (not is_stabilizer) and any(kw in title_s for kw in ("優勝戦", "準優勝", "ドリーム", "選抜", "特選")):
        score += 3.5

    score = round(max(0.0, min(99.9, score)), 1)

    # 厳格な採用判定（無理に数合わせをしない！）
    skip_reason = ""
    if is_red:
        skip_reason = "絶対見送りセンサー（赤信号）"
    elif f2_in:
        skip_reason = "イン艇F2持ち（大波乱リスク）"
    elif is_b_chaos:
        skip_reason = "A1不在のB級戦（運ゲー回避）"
    elif is_stabilizer and (is_yellow or not has_strong_2c) and score < 68.0:
        skip_reason = "安定板・荒天水面（波乱回避）"
    elif torigami_status == "TRAP":
        skip_reason = "ガミり危険（4点でも安目すぎ）"
    elif score < 55.0:
        skip_reason = "厳選スコア基準未満"

    is_qualified = (skip_reason == "")
    if not is_qualified:
        tier = "SKIP"
    elif score >= 76.0:
        tier = "S"
    elif score >= 65.0:
        tier = "A"
    else:
        tier = "B"

    if not reasons and is_qualified:
        reasons.append("堅実バランス型")

    return {
        "selection_score": score,
        "tier": tier,
        "is_qualified": is_qualified,
        "skip_reason": skip_reason,
        "pick_mode": pick_mode,
        "torigami_status": torigami_status,
        "is_stabilizer": is_stabilizer,
        "top6_combos": top6,
        "recommended_combos": recommended_combos,
        "top6_prob": round(rec_prob * 100.0, 1),
        "est_min_odds": round(est_min_odds, 1) if est_min_odds is not None else None,
        "est_avg_odds": round(est_avg_odds, 1) if est_avg_odds is not None else None,
        "ev_count": len(ev_picks),
        "max_ev": round(max_ev, 2),
        "venue_bonus": round(venue_bonus, 1),
        "half_bonus": round(half_bonus, 1),
        "recent_bonus": round(recent_bonus, 1),
        "fav_band_bonus": round(fav_band_bonus, 1),
        "trend_tag": trend_tag,
        "reasons": reasons[:3],
    }


def main():
    today_str = datetime.datetime.now().strftime("%Y%m%d")
    parser = argparse.ArgumentParser(description="競艇AI Ver.7")
    parser.add_argument("--place", required=True, help="開催場 (例: 平和島)")
    parser.add_argument("--race", required=True, type=int, help="レース番号 (1〜12)")
    parser.add_argument("--date", default=today_str, help=f"開催日 YYYYMMDD (省略時は今日: {today_str})")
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
