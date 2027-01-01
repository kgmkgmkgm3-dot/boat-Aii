import copy
import datetime
import json
import os
import re
import time
from collections import defaultdict
import streamlit as st
import boat_ai
import gemini_analyst

JST = datetime.timezone(datetime.timedelta(hours=9))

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

# 初期状態のセット
if "ai_weights" not in st.session_state:
    st.session_state["ai_weights"] = boat_ai.load_weights()
if "active_mode" not in st.session_state:
    st.session_state["active_mode"] = "predict"
if "selected_place" not in st.session_state:
    st.session_state["selected_place"] = "大村"
if "bt_selected_place" not in st.session_state:
    st.session_state["bt_selected_place"] = "大村"
if "race_no" not in st.session_state:
    st.session_state["race_no"] = 1
if "budget_yen" not in st.session_state:
    st.session_state["budget_yen"] = 1000

place_names = list(boat_ai.PLACES.keys())
code_to_place = {code: name for name, code in boat_ai.PLACES.items()}
POPULAR_PLACES = ["大村", "住之江", "平和島", "戸田", "蒲郡", "福岡"]

# 競艇公式6色
BOAT_STYLE = {
    1: ("#F8FAFC", "#0F172A", "#CBD5E1"),
    2: ("#1E293B", "#F8FAFC", "#64748B"),
    3: ("#DC2626", "#FFFFFF", "#EF4444"),
    4: ("#2563EB", "#FFFFFF", "#3B82F6"),
    5: ("#FACC15", "#0F172A", "#EAB308"),
    6: ("#16A34A", "#FFFFFF", "#22C55E"),
}

# 予想印スタイル
MARK_STYLE = {
    "◎": ("#FF3B6B", "rgba(255, 59, 107, 0.18)"),
    "○": ("#00E5C3", "rgba(0, 229, 195, 0.18)"),
    "▲": ("#FACC15", "rgba(250, 204, 21, 0.18)"),
    "△": ("#60A5FA", "rgba(96, 165, 250, 0.18)"),
    "☆": ("#94A3B8", "rgba(148, 163, 184, 0.16)"),
    "":  ("#475569", "transparent"),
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
    padding-top: 0.85rem;
    padding-bottom: 3.5rem;
    max-width: 680px;
}

/* ウィンチケット風ダーク＆エメラルド配色 */
.brand-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 2px 2px 11px 2px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.18);
    margin-bottom: 12px;
}
.brand-title {
    font-size: 21px;
    font-weight: 900;
    letter-spacing: 0.05em;
    color: #FFFFFF;
}
.brand-accent { color: #00E5C3; }
.brand-tag {
    font-size: 11px;
    font-weight: 800;
    padding: 4px 10px;
    border-radius: 999px;
    background: rgba(0, 229, 195, 0.14);
    color: #5EEAD4;
    border: 1px solid rgba(0, 229, 195, 0.38);
}

/* ボタン全般 */
.stButton > button {
    border-radius: 11px;
    font-weight: 800;
    font-size: 13.5px;
    min-height: 42px;
    background-color: #161F33;
    color: #E2E8F0;
    border: 1px solid rgba(148, 163, 184, 0.28);
    transition: all 0.14s ease;
}
.stButton > button:hover {
    background-color: #1F2C47;
    border-color: rgba(0, 229, 195, 0.6);
    color: #FFFFFF;
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #00C6A7 0%, #0EA5E9 100%);
    color: #06131F;
    font-weight: 900;
    border: none;
    box-shadow: 0 4px 16px rgba(0, 198, 167, 0.32);
}
.stButton > button[kind="primary"]:hover {
    filter: brightness(1.08);
    color: #06131F;
}

/* リンクボタン（テレボート用） */
.stLinkButton > a {
    border-radius: 11px !important;
    font-weight: 800 !important;
    background: #161F33 !important;
    border: 1px solid rgba(0, 229, 195, 0.4) !important;
    color: #5EEAD4 !important;
}

/* セレクト＆日付入力 */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
    background-color: #161F33 !important;
    border-color: rgba(148, 163, 184, 0.32) !important;
    color: #FFFFFF !important;
    border-radius: 10px !important;
}

/* 見出し */
.panel-label {
    font-size: 12px;
    font-weight: 800;
    color: #5EEAD4;
    margin: 12px 0 6px 2px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.panel-sub {
    font-size: 11px;
    color: #94A3B8;
    font-weight: 600;
}
.sec-label {
    font-size: 12px;
    font-weight: 800;
    color: #E2E8F0;
    margin: 15px 0 8px 2px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.sec-sub {
    font-size: 11px;
    color: #94A3B8;
    font-weight: 600;
}

/* タブ */
.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: #111827;
    padding: 5px;
    border-radius: 12px;
    border: 1px solid rgba(148, 163, 184, 0.2);
}
.stTabs [data-baseweb="tab"] {
    flex: 1;
    border-radius: 9px;
    padding: 9px 8px;
    font-size: 13px;
    font-weight: 800;
    color: #94A3B8;
    justify-content: center;
}
.stTabs [aria-selected="true"] {
    background: #1E293B !important;
    color: #00E5C3 !important;
}
.stTabs [data-baseweb="tab-highlight"] { display: none; }

/* レースヘッダー＆自信度バナー */
.race-hero {
    background: linear-gradient(180deg, #17223B 0%, #111827 100%);
    border: 1px solid rgba(148, 163, 184, 0.24);
    border-radius: 14px;
    padding: 14px 16px;
    margin: 12px 0 10px 0;
}
.race-hero-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.race-hero-name {
    font-size: 21px;
    font-weight: 900;
    color: #FFFFFF;
}
.race-hero-date {
    font-size: 12px;
    color: #94A3B8;
    font-weight: 700;
}
.race-hero-sub {
    font-size: 12px;
    color: #94A3B8;
    margin-top: 2px;
}
.chip-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 9px;
}
.info-chip {
    font-size: 11px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 6px;
    background: rgba(148, 163, 184, 0.14);
    color: #E2E8F0;
    border: 1px solid rgba(148, 163, 184, 0.22);
}
.info-chip-ok {
    background: rgba(0, 229, 195, 0.15);
    color: #5EEAD4;
    border-color: rgba(0, 229, 195, 0.4);
}
.info-chip-warn {
    background: rgba(245, 158, 11, 0.18);
    color: #FDE68A;
    border-color: rgba(245, 158, 11, 0.4);
}
.info-chip-boost {
    background: rgba(56, 189, 248, 0.18);
    color: #BAE6FD;
    border-color: rgba(56, 189, 248, 0.4);
}

/* ウィンチケット風 自信度＆結論カード */
.wt-verdict {
    background: linear-gradient(135deg, #142638 0%, #111827 75%);
    border: 1.5px solid rgba(0, 229, 195, 0.45);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 12px;
}
.wt-verdict-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
}
.conf-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 900;
    padding: 4px 11px;
    border-radius: 8px;
}
.conf-s { background: linear-gradient(135deg, #F59E0B, #EF4444); color: #FFFFFF; }
.conf-a { background: #00E5C3; color: #06131F; }
.conf-b { background: #38BDF8; color: #06131F; }
.conf-skip { background: rgba(148, 163, 184, 0.25); color: #E2E8F0; }
.conf-reason {
    font-size: 12px;
    color: #CBD5E1;
    font-weight: 600;
}
.wt-grid-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 7px 0;
    border-top: 1px solid rgba(148, 163, 184, 0.14);
}
.wt-lbl { font-size: 12px; font-weight: 700; color: #94A3B8; }
.wt-val { font-size: 14px; font-weight: 800; color: #FFFFFF; text-align: right; }

/* 予想印＆艇番バッジ */
.boat-badge {
    display: inline-flex; align-items: center; justify-content: center;
    width: 30px; height: 30px; border-radius: 8px; font-weight: 900;
    font-size: 15px; line-height: 1; flex-shrink: 0;
}
.boat-badge-sm {
    display: inline-flex; align-items: center; justify-content: center;
    width: 24px; height: 24px; border-radius: 6px; font-weight: 900;
    font-size: 13px; line-height: 1; flex-shrink: 0;
}
.mark-pill {
    display: inline-flex; align-items: center; justify-content: center;
    width: 28px; height: 28px; border-radius: 999px;
    font-size: 16px; font-weight: 900; flex-shrink: 0;
}

/* 出走表カード（ウィンチケット風コンパクト） */
.wt-racer {
    background: #141D30;
    border: 1px solid rgba(148, 163, 184, 0.2);
    border-radius: 12px;
    padding: 10px 12px;
    margin-bottom: 7px;
}
.wt-racer-honmei {
    border-color: rgba(255, 59, 107, 0.55);
    background: linear-gradient(135deg, rgba(255, 59, 107, 0.09) 0%, #141D30 65%);
}
.wt-racer-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.wt-racer-left {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
}
.racer-name {
    font-size: 15px; font-weight: 800; color: #FFFFFF;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.class-tag {
    font-size: 10px; font-weight: 800; padding: 1px 5px; border-radius: 4px;
    background: rgba(148, 163, 184, 0.2); color: #E2E8F0; margin-left: 5px;
    vertical-align: middle;
}
.class-a1 { background: rgba(245, 158, 11, 0.24); color: #FDE68A; }
.boost-dot { font-size: 10.5px; font-weight: 800; color: #38BDF8; margin-left: 4px; }
.prob-val { font-size: 18px; font-weight: 900; color: #FFFFFF; line-height: 1.05; }
.score-sub { font-size: 11px; color: #94A3B8; font-weight: 600; }

.bar-track {
    width: 100%; height: 4px; border-radius: 999px;
    background: rgba(148, 163, 184, 0.16); margin: 7px 0 6px 0; overflow: hidden;
}
.bar-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #00E5C3 0%, #38BDF8 100%);
}
.metrics-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px;
    font-size: 11.5px; color: #94A3B8;
}
.metrics-grid b { color: #F8FAFC; font-weight: 800; }

/* 資金配分カード */
.alloc-summary {
    background: #141D30;
    border: 1px solid rgba(0, 229, 195, 0.35);
    border-radius: 12px;
    padding: 12px 14px;
    margin: 8px 0 10px 0;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    text-align: center;
}
.alloc-k { font-size: 11px; color: #94A3B8; font-weight: 700; }
.alloc-v { font-size: 16px; color: #FFFFFF; font-weight: 900; margin-top: 2px; }
.alloc-v-pos { color: #00E5C3; }

.bet-card {
    background: #141D30;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 12px;
    padding: 11px 13px;
    margin-bottom: 8px;
}
.bet-card-ev {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.14) 0%, #141D30 75%);
    border: 1.5px solid rgba(245, 158, 11, 0.52);
}
.bet-card-trap {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.13) 0%, #141D30 75%);
    border: 1px solid rgba(239, 68, 68, 0.42);
}
.bet-row-main {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.bet-row-alloc {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    margin-top: 8px; padding-top: 7px;
    border-top: 1px dashed rgba(148, 163, 184, 0.18);
    font-size: 12.5px;
}
.stake-pill {
    background: #00E5C3;
    color: #06131F;
    font-weight: 900;
    padding: 2px 10px;
    border-radius: 6px;
    font-size: 13px;
}
.payout-ok { color: #5EEAD4; font-weight: 800; }
.payout-ng { color: #FCA5A5; font-weight: 800; }

.bet-odds { font-size: 16.5px; font-weight: 900; color: #FFFFFF; }
.bet-prob { font-size: 11.5px; color: #CBD5E1; margin-top: 2px; }
.ev-badge {
    display: inline-block; font-size: 11px; font-weight: 900;
    padding: 2px 7px; border-radius: 6px; margin-left: 5px;
}
.ev-high { background: #F59E0B; color: #0F172A; }
.ev-mid { background: rgba(148, 163, 184, 0.22); color: #E2E8F0; }
.ev-trap { background: rgba(239, 68, 68, 0.25); color: #FECACA; }
.dist-tag {
    display: inline-block; font-size: 10.5px; font-weight: 800;
    padding: 2px 6px; border-radius: 5px; margin-top: 4px;
    background: rgba(0, 229, 195, 0.18); color: #5EEAD4;
}

/* カンペボックス */
.kanpe-box {
    background: #0F172A;
    border: 1px solid rgba(148, 163, 184, 0.24);
    border-radius: 10px;
    padding: 10px 13px;
    margin: 8px 0 10px 0;
    font-size: 13px;
    color: #F8FAFC;
    line-height: 1.7;
}

/* バックテストカード */
.bt-summary-grid {
    display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin: 12px 0 14px 0;
}
.bt-sum-card {
    background: #141D30; border: 1px solid rgba(148, 163, 184, 0.26);
    border-radius: 14px; padding: 13px 14px;
}
.bt-sum-card-ev { border-color: rgba(245, 158, 11, 0.52); }
.bt-sum-title { font-size: 12px; font-weight: 800; color: #CBD5E1; margin-bottom: 5px; }
.bt-sum-roi { font-size: 25px; font-weight: 900; line-height: 1.1; }
.bt-pos { color: #00E5C3; }
.bt-neg { color: #F87171; }
.bt-flat { color: #F8FAFC; }
.bt-sum-meta { font-size: 12px; color: #E2E8F0; margin-top: 7px; line-height: 1.6; }

.bt-race-card {
    background: #141D30; border: 1px solid rgba(148, 163, 184, 0.2);
    border-radius: 12px; padding: 11px 13px; margin-bottom: 8px;
}
.bt-race-card-hit {
    border-color: rgba(0, 229, 195, 0.55);
    background: linear-gradient(135deg, rgba(0, 229, 195, 0.1) 0%, #141D30 70%);
}
.bt-race-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 7px; }
.bt-race-no { font-size: 15.5px; font-weight: 900; color: #FFFFFF; min-width: 34px; }
.bt-payout { font-size: 14.5px; font-weight: 900; color: #FCD34D; }
.bt-strat-row {
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
    font-size: 12px; padding-top: 6px; border-top: 1px solid rgba(148, 163, 184, 0.14); margin-top: 6px;
}
.bt-pill { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 6px; white-space: nowrap; }
.bt-pill-hit { background: rgba(0, 229, 195, 0.22); color: #5EEAD4; }
.bt-pill-miss { background: rgba(148, 163, 184, 0.18); color: #CBD5E1; }
.bt-pill-skip { background: rgba(56, 189, 248, 0.16); color: #BAE6FD; }
.bt-combos { font-size: 12px; color: #CBD5E1; margin-top: 3px; word-break: break-word; }
.bt-hit-comb { color: #5EEAD4; font-weight: 900; text-decoration: underline; }

.learn-box {
    background: linear-gradient(135deg, rgba(0, 229, 195, 0.14) 0%, #141D30 70%);
    border: 1px solid rgba(0, 229, 195, 0.45);
    border-radius: 14px; padding: 13px 15px; margin: 12px 0 10px 0;
}
.learn-title { font-size: 14px; font-weight: 800; color: #5EEAD4; margin-bottom: 5px; }
.learn-text { font-size: 12.5px; color: #E2E8F0; line-height: 1.65; }

.note-box {
    background: rgba(56, 189, 248, 0.08);
    border-left: 3.5px solid #00E5C3;
    border-radius: 0 10px 10px 0;
    padding: 10px 13px;
    margin-bottom: 12px;
    font-size: 12.5px;
    color: #E2E8F0;
    line-height: 1.65;
}
.guide-card {
    background: #141D30;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
    padding: 15px 17px;
    margin-top: 14px;
}
.guide-title { font-size: 14px; font-weight: 800; color: #FFFFFF; margin-bottom: 8px; }
.guide-step { font-size: 13px; color: #CBD5E1; line-height: 1.75; }
.guide-step b { color: #00E5C3; }
.empty-box {
    background: #141D30;
    border: 1px dashed rgba(148, 163, 184, 0.32);
    border-radius: 12px;
    padding: 16px;
    text-align: center;
    font-size: 12.5px;
    color: #CBD5E1;
    line-height: 1.65;
}
</style>
""",
    unsafe_allow_html=True,
)


# ============================================================
# 便利関数（当日開催場取得・自動資金配分・自信度・カンペ）
# ============================================================
@st.cache_data(ttl=600, show_spinner=False)
def fetch_active_places(date_str: str) -> list:
    """公式サイトから指定日に開催中の場一覧を自動取得（10分キャッシュ）"""
    url = f"https://boatrace.jp/owpc/pc/race/index?hd={date_str}"
    found = []
    try:
        soup = boat_ai.fetch_soup(url, retries=1)
        for a in soup.select('a[href*="jcd="]'):
            href = a.get("href", "")
            m = re.search(r"jcd=(\d{2})", href)
            if m:
                name = code_to_place.get(m.group(1))
                if name and name not in found:
                    found.append(name)
    except Exception:
        pass
    return found


def pick_chips(label: str, options: list, current_val, key: str, fmt_fn=None):
    """スマホでも綺麗に折り返すワンタップボタン（st.pills対応＋自動フォールバック）"""
    if hasattr(st, "pills"):
        default_val = current_val if current_val in options else options[0]
        picked = st.pills(
            label,
            options=options,
            default=default_val,
            selection_mode="single",
            format_func=fmt_fn if fmt_fn else (lambda x: str(x)),
            key=key,
            label_visibility="collapsed",
        )
        return picked if picked is not None else default_val
    # 古いStreamlit向けフォールバック
    idx = options.index(current_val) if current_val in options else 0
    return st.selectbox(
        label,
        options=options,
        index=idx,
        format_func=fmt_fn if fmt_fn else (lambda x: str(x)),
        key=f"fb_{key}",
        label_visibility="collapsed",
    )


def compute_confidence(ranked: list, ev_list: list, odds_map: dict) -> dict:
    if not odds_map:
        return {
            "grade": "暫定",
            "cls": "conf-skip",
            "reason": "オッズ未発売のため印＆展開のみ",
        }
    if not ev_list:
        return {
            "grade": "見送り",
            "cls": "conf-skip",
            "reason": "お宝買い目なし・無理に買わずケン推奨",
        }
    max_ev = max(x[3] for x in ev_list)
    top1_prob = ranked[0]["win_prob"] if ranked else 0.0
    if max_ev >= 1.50 or (len(ev_list) >= 2 and max_ev >= 1.30):
        return {
            "grade": "自信度 S",
            "cls": "conf-s",
            "reason": f"大チャンス！最大期待値 {max_ev:.2f} のお宝あり",
        }
    if max_ev >= 1.22 or (top1_prob >= 0.50 and max_ev >= 1.15):
        return {
            "grade": "自信度 A",
            "cls": "conf-a",
            "reason": f"狙い目！割安＆期待値 {max_ev:.2f} を確認",
        }
    return {
        "grade": "自信度 B",
        "cls": "conf-b",
        "reason": f"小額勝負向け（最大期待値 {max_ev:.2f}）",
    }


def allocate_budget(items: list, budget: int, mode: str = "even_return") -> dict:
    """ウィンチケット風の自動・資金配分（100円単位・トリガミ防止）"""
    valid = [it for it in items if it.get("odd") and it["odd"] > 0]
    if not valid:
        return {"rows": [], "total_cost": 0, "min_payout": 0, "max_payout": 0, "torigami": 0, "trimmed": False}

    units = max(1, int(budget) // 100)
    trimmed = False
    if units < len(valid):
        selected = valid[:units]
        trimmed = True
    else:
        selected = list(valid)

    n = len(selected)
    stakes = [100] * n
    rem_units = units - n

    if mode == "even_return":
        # いちばん払戻が少ない買い目に100円ずつ上乗せしてトリガミを防ぐ
        for _ in range(rem_units):
            min_idx = min(
                range(n),
                key=lambda i: (stakes[i] * selected[i]["odd"], -selected[i].get("prob", 0.0)),
            )
            stakes[min_idx] += 100
    else:
        # 均等買い
        base_extra = (rem_units // n) * 100
        leftover = rem_units % n
        for i in range(n):
            stakes[i] += base_extra + (100 if i < leftover else 0)

    total_cost = sum(stakes)
    out_rows = []
    payouts = []
    torigami = 0

    for item, st_yen in zip(selected, stakes):
        pay = int(round(st_yen * item["odd"]))
        profit = pay - total_cost
        is_tg = pay < total_cost
        if is_tg:
            torigami += 1
        payouts.append(pay)
        row = dict(item)
        row["stake"] = st_yen
        row["payout"] = pay
        row["profit"] = profit
        row["is_torigami"] = is_tg
        out_rows.append(row)

    return {
        "rows": out_rows,
        "total_cost": total_cost,
        "min_payout": min(payouts) if payouts else 0,
        "max_payout": max(payouts) if payouts else 0,
        "torigami": torigami,
        "trimmed": trimmed,
    }


def format_formation_lines(combos: list) -> list:
    """買い目をテレボートに打ち込みやすい短縮表記にまとめる"""
    grouped = defaultdict(list)
    order = []
    for b1, b2, b3 in combos:
        key = (b1, b2)
        if key not in grouped:
            order.append(key)
        if b3 not in grouped[key]:
            grouped[key].append(b3)
    return [f"{b1} - {b2} - {','.join(str(x) for x in grouped[(b1, b2)])}" for b1, b2 in order]


def boat_badge(num: int, small: bool = False) -> str:
    bg, fg, bd = BOAT_STYLE.get(num, ("#64748B", "#FFFFFF", "#64748B"))
    cls = "boat-badge-sm" if small else "boat-badge"
    return f'<span class="{cls}" style="background:{bg};color:{fg};border:1.5px solid {bd};">{num}</span>'


def mark_badge(mark: str) -> str:
    fg, bg = MARK_STYLE.get(mark, ("#64748B", "transparent"))
    txt = mark if mark else "・"
    return f'<span class="mark-pill" style="color:{fg};background:{bg};">{txt}</span>'


def combo_html(b1: int, b2: int, b3: int) -> str:
    return (
        f'<span style="display:inline-flex;align-items:center;gap:4px;">'
        f'{boat_badge(b1, True)}<span style="color:#64748B;font-weight:800;">-</span>'
        f'{boat_badge(b2, True)}<span style="color:#64748B;font-weight:800;">-</span>'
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


# パスワード保護（設定時のみ）
if APP_PASSWORD:
    if not st.session_state.get("unlocked"):
        st.markdown(
            '<div class="brand-bar"><div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
            '<div class="brand-tag">PRIVATE</div></div>',
            unsafe_allow_html=True,
        )
        pin = st.text_input("パスワード", type="password", placeholder="パスワードを入力")
        if st.button("ログイン", type="primary", use_container_width=True):
            if pin == APP_PASSWORD:
                st.session_state["unlocked"] = True
                st.rerun()
            else:
                st.error("パスワードが違います")
        st.stop()


ai_weights = st.session_state["ai_weights"]
trained_n = ai_weights.get("trained_races", 0)
brain_tag = f"学習済 {trained_n}R" if trained_n > 0 else "気象・歪み・自動配分"

# ブランドヘッダー
st.markdown(
    f'<div class="brand-bar">'
    f'<div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
    f'<div class="brand-tag">{brain_tag}</div>'
    f'</div>',
    unsafe_allow_html=True,
)


# 3つのメインナビボタン
def set_mode(m: str):
    st.session_state["active_mode"] = m


nav1, nav2, nav3 = st.columns(3)
with nav1:
    st.button(
        "🎯 レース予想",
        on_click=set_mode,
        args=("predict",),
        type="primary" if st.session_state["active_mode"] == "predict" else "secondary",
        use_container_width=True,
    )
with nav2:
    st.button(
        "📊 答え合わせ",
        on_click=set_mode,
        args=("backtest",),
        type="primary" if st.session_state["active_mode"] == "backtest" else "secondary",
        use_container_width=True,
    )
with nav3:
    st.button(
        "🧠 AI脳みそ",
        on_click=set_mode,
        args=("brain",),
        type="primary" if st.session_state["active_mode"] == "brain" else "secondary",
        use_container_width=True,
    )

today_jst = datetime.datetime.now(JST).date()
active_mode = st.session_state["active_mode"]


# ============================================================
# モード1：🎯 レース予想（ウィンチケット風スマホUI）
# ============================================================
if active_mode == "predict":
    picked_date = st.session_state.get("single_date", today_jst)
    date_str = picked_date.strftime("%Y%m%d")
    live_places = fetch_active_places(date_str)

    if live_places:
        st.markdown(
            f'<div class="panel-label"><span>① 開催中のレース場（{len(live_places)}場）</span>'
            f'<span class="panel-sub">{picked_date.strftime("%m/%d")} 開催</span></div>',
            unsafe_allow_html=True,
        )
        place_pool = live_places
        if st.session_state["selected_place"] not in place_pool:
            st.session_state["selected_place"] = place_pool[0]
    else:
        st.markdown(
            '<div class="panel-label"><span>① 開催場を選ぶ</span><span class="panel-sub">人気場ショートカット</span></div>',
            unsafe_allow_html=True,
        )
        place_pool = POPULAR_PLACES

    picked_place = pick_chips(
        "開催場",
        place_pool,
        st.session_state["selected_place"],
        key=f"chips_place_{date_str}",
    )
    st.session_state["selected_place"] = picked_place

    with st.expander("📅 別の日付・全24場・注目艇・設定", expanded=False):
        dc1, dc2 = st.columns(2)
        with dc1:
            new_date = st.date_input("開催日", value=picked_date, key="single_date")
            date_str = new_date.strftime("%Y%m%d")
        with dc2:
            manual_idx = place_names.index(st.session_state["selected_place"])
            manual_place = st.selectbox(
                "全24場から直接選ぶ",
                place_names,
                index=manual_idx,
                format_func=lambda p: f"{boat_ai.PLACES[p]} {p}",
                key="manual_place_select",
            )
            if manual_place != st.session_state["selected_place"]:
                st.session_state["selected_place"] = manual_place

        boaters_labels = st.multiselect(
            "ボーターズ注目艇（評価が高い順にタップ）",
            options=[1, 2, 3, 4, 5, 6],
            format_func=lambda n: f"{n}号艇",
        )
        sw1, sw2 = st.columns(2)
        with sw1:
            use_ai = st.toggle("🤖 Gemini 展開推理", value=True)
        with sw2:
            use_retry = st.toggle("⏱ 直前2分おき待機", value=False)

    place = st.session_state["selected_place"]

    st.markdown(
        '<div class="panel-label"><span>② レース番号（ワンタップ）</span><span class="panel-sub">1R 〜 12R</span></div>',
        unsafe_allow_html=True,
    )
    race = pick_chips(
        "レース番号",
        list(range(1, 13)),
        st.session_state["race_no"],
        key="chips_race_no",
        fmt_fn=lambda r: f"{r}R",
    )
    st.session_state["race_no"] = race

    run_btn = st.button(
        f"⚡ {place} {race}R を予想する",
        type="primary",
        use_container_width=True,
    )

    if run_btn:
        jcd = boat_ai.PLACES[place]
        with st.spinner(f"{place} {race}R の出走表・気象・オッズを取得中..."):
            try:
                data = boat_ai.parse_racelist(date_str, jcd, race)
                data["place"] = place
            except Exception as e:
                st.error(f"出走表を取得できませんでした（開催日や場を確認してください）：{e}")
                st.stop()

            max_attempts = 4 if use_retry else 1
            before = None
            wait_box = st.empty()
            for attempt in range(1, max_attempts + 1):
                try:
                    before = boat_ai.parse_beforeinfo(date_str, jcd, race)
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

            odds_map = boat_ai.fetch_trifecta_odds(date_str, jcd, race)

        ranked, trifecta_probs, notes = boat_ai.score_boats(data, boaters_labels, weights=ai_weights)
        distortion = boat_ai.analyze_market_distortion(trifecta_probs, odds_map)
        top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
        ev_list = distortion["ev_picks"]

        ai_report = ""
        if use_ai:
            with st.spinner("Gemini AI が展開と勝負度を推理中..."):
                prompt = gemini_analyst.build_prompt(
                    data, ranked, notes, top_prob, ev_list, odds_map, boaters_labels, distortion, ai_weights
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
            "distortion": distortion,
            "odds_map": odds_map,
            "boaters": boaters_labels,
            "use_ai": use_ai,
            "ai_report": ai_report,
        }

    res = st.session_state.get("last_result")
    if not res:
        st.markdown(
            '<div class="guide-card">'
            '<div class="guide-title">⚡ かんたん使い方（最短3タップ）</div>'
            '<div class="guide-step"><b>1.</b> 上の「開催中の場」から好きな場をタップ</div>'
            '<div class="guide-step"><b>2.</b> 「1R〜12R」をタップして「予想する」を押すだけ</div>'
            '<div class="guide-step"><b>3.</b> <b>自信度・予想印（◎○▲）・自動の資金配分</b>がパッと出ます</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        data = res["data"]
        ranked = res["ranked"]
        notes = res["notes"]
        top_prob = res["top_prob"]
        ev_list = res["ev_list"]
        distortion = res.get("distortion", {"detail_map": {}, "overbet_traps": []})
        detail_map = distortion.get("detail_map", {})
        traps = distortion.get("overbet_traps", [])
        odds_map = res["odds_map"]
        raw_by_boat = {b["boat"]: b for b in data["boats"]}

        # 予想印マップ（AI順位 → ◎○▲△☆）
        marks_order = ["◎", "○", "▲", "△", "☆", ""]
        boat_to_mark = {r["boat"]: marks_order[min(i, 5)] for i, r in enumerate(ranked)}
        ranked_by_boat = {r["boat"]: (i + 1, r) for i, r in enumerate(ranked)}

        # レースヘッダー＆気象チップ
        chips = []
        if data.get("beforeinfo_updated"):
            chips.append('<span class="info-chip info-chip-ok">直前情報 反映済</span>')
        else:
            chips.append('<span class="info-chip info-chip-warn">直前未更新（出走表）</span>')
        for k, v in data.get("weather", {}).items():
            if any(w in k for w in ("風速", "風向", "波高", "天候", "気温")) and k != "風向コード":
                chips.append(f'<span class="info-chip">{k} {v}</span>')
        if res["boaters"]:
            b_txt = "›".join(f"{n}" for n in res["boaters"])
            chips.append(f'<span class="info-chip info-chip-boost">注目 {b_txt}号艇</span>')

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

        # ウィンチケット風 自信度＆結論カード
        conf = compute_confidence(ranked, ev_list, odds_map)
        top1 = ranked[0] if ranked else None
        top2 = ranked[1] if len(ranked) > 1 else None
        honmei_html = (
            f'{mark_badge("◎")}{boat_badge(top1["boat"], True)} '
            f'<span>{top1["name"]} ({top1["win_prob"]*100:.1f}%)</span>'
            if top1 else "-"
        )
        taikou_html = (
            f'{mark_badge("○")}{boat_badge(top2["boat"], True)} '
            f'<span>{top2["name"]} ({top2["win_prob"]*100:.1f}%)</span>'
            if top2 else "-"
        )
        if ev_list:
            pick_combos = [c for c, _, _, _ in ev_list[:4]]
            kanpe_txt = " ／ ".join(format_formation_lines(pick_combos))
        elif odds_map:
            kanpe_txt = "お宝なし → 無理に買わず見送り"
        else:
            pick_combos = [c for c, _ in top_prob[:4]]
            kanpe_txt = " ／ ".join(format_formation_lines(pick_combos))

        st.markdown(
            f'<div class="wt-verdict">'
            f'<div class="wt-verdict-head">'
            f'<span class="conf-badge {conf["cls"]}">{conf["grade"]}</span>'
            f'<span class="conf-reason">{conf["reason"]}</span>'
            f'</div>'
            f'<div class="wt-grid-row">'
            f'<span class="wt-lbl">本命 ◎</span>'
            f'<span class="wt-val" style="display:flex;align-items:center;gap:5px;">{honmei_html}</span>'
            f'</div>'
            f'<div class="wt-grid-row">'
            f'<span class="wt-lbl">対抗 ○</span>'
            f'<span class="wt-val" style="display:flex;align-items:center;gap:5px;">{taikou_html}</span>'
            f'</div>'
            f'<div class="wt-grid-row">'
            f'<span class="wt-lbl">お宝カンペ</span>'
            f'<span class="wt-val" style="color:#FDE68A;">{kanpe_txt}</span>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if notes:
            note_lines = "<br>".join(f"・{n}" for n in notes)
            st.markdown(f'<div class="note-box">{note_lines}</div>', unsafe_allow_html=True)

        # ウィンチケット風 3タブ（出走表＆印 ／ 買い目＆自動資金配分 ／ AI展開）
        if res["use_ai"]:
            tab_card, tab_bet, tab_ai = st.tabs(["🚤 出走表・印", "💰 買い目・配分", "🤖 AI展開"])
        else:
            tab_card, tab_bet = st.tabs(["🚤 出走表・印", "💰 買い目・配分"])
            tab_ai = None

        # --- タブ1：ウィンチケット風 出走表（公式6色＋予想印◎○▲△☆） ---
        with tab_card:
            sort_mode = pick_chips(
                "並び順",
                ["枠番順（出走表）", "AI強い順"],
                "枠番順（出走表）",
                key="sort_card_mode",
            )
            max_prob = max((r["win_prob"] for r in ranked), default=0.5)

            if sort_mode == "枠番順（出走表）":
                display_list = [ranked_by_boat[b_no] for b_no in range(1, 7) if b_no in ranked_by_boat]
            else:
                display_list = [(i + 1, r) for i, r in enumerate(ranked)]

            for rank_i, r in display_list:
                raw = raw_by_boat.get(r["boat"], {})
                mark = boat_to_mark.get(r["boat"], "")
                ex_s = f"{r['ex_time']:.2f}" if r["ex_time"] is not None else "-"
                st_ex = raw.get("st_exhibit") or "-"
                f_txt = raw.get("F", "-")
                pct = r["win_prob"] * 100
                bar_w = min(100, int(r["win_prob"] / max(max_prob, 0.01) * 100))

                card_cls = "wt-racer wt-racer-honmei" if mark == "◎" else "wt-racer"
                c_cls = "class-tag class-a1" if r["class"] == "A1" else "class-tag"
                boost_html = '<span class="boost-dot">★注目</span>' if r["boaters_boost"] > 0 else ""

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="wt-racer-top">'
                    f'<div class="wt-racer-left">'
                    f'{boat_badge(r["boat"])}'
                    f'{mark_badge(mark)}'
                    f'<div style="min-width:0;">'
                    f'<span class="racer-name">{r["name"]}</span>'
                    f'<span class="{c_cls}">{r["class"]}</span>{boost_html}'
                    f'</div></div>'
                    f'<div style="text-align:right;flex-shrink:0;">'
                    f'<div class="prob-val">{pct:.1f}%</div>'
                    f'<div class="score-sub">AI {rank_i}位</div>'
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

        # --- タブ2：ウィンチケット風 買い目＆自動・資金配分 ---
        with tab_bet:
            if odds_map:
                st.markdown(
                    '<div class="sec-label"><span>💴 自動・資金配分（トリガミ防止）</span><span class="sec-sub">予算を選ぶだけ</span></div>',
                    unsafe_allow_html=True,
                )

                budget_choice = pick_chips(
                    "予算",
                    [500, 1000, 2000, 3000, 5000],
                    st.session_state["budget_yen"],
                    key="chips_budget",
                    fmt_fn=lambda y: f"¥{y:,}",
                )
                st.session_state["budget_yen"] = budget_choice

                ac1, ac2 = st.columns(2)
                with ac1:
                    default_target = "💎 お宝厳選（最大4点）" if ev_list else "🎯 的中重視（上位6点）"
                    alloc_target = st.selectbox(
                        "配分する買い目",
                        ["💎 お宝厳選（最大4点）", "🎯 的中重視（上位6点）"],
                        index=0 if default_target.startswith("💎") else 1,
                        key="alloc_target_sel",
                    )
                with ac2:
                    alloc_mode_label = st.selectbox(
                        "お金の分け方",
                        ["トリガミ防止（均等払戻）", "ぜんぶ同じ金額（均等買い）"],
                        key="alloc_mode_sel",
                    )
                alloc_mode = "even_return" if "トリガミ" in alloc_mode_label else "even_stake"

                if alloc_target.startswith("💎"):
                    target_items = [
                        {
                            "comb": c,
                            "prob": p,
                            "odd": o,
                            "ev": e,
                            "detail": detail_map.get(c, {}),
                            "is_ev": True,
                        }
                        for c, p, o, e in ev_list[:4]
                    ]
                else:
                    target_items = [
                        {
                            "comb": c,
                            "prob": p,
                            "odd": odds_map.get(c),
                            "ev": (p * odds_map[c]) if odds_map.get(c) else 0.0,
                            "detail": detail_map.get(c, {}),
                            "is_ev": (odds_map.get(c) is not None and p * odds_map[c] >= 1.1),
                        }
                        for c, p in top_prob
                    ]

                if not target_items:
                    st.markdown(
                        '<div class="empty-box">お宝厳選（確率3%↑ ＆ EV 1.1↑）を満たす買い目がありません。<br>'
                        '見送り（ケン）するか、上の「配分する買い目」を「🎯 的中重視」に切り替えて確認してください。</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    alloc = allocate_budget(target_items, budget_choice, mode=alloc_mode)

                    if alloc["trimmed"]:
                        st.caption(f"※ 予算 ¥{budget_choice:,} に合わせて、上位 {len(alloc['rows'])} 点に絞って配分しました。")

                    # 見込み払戻サマリー
                    min_p = alloc["min_payout"]
                    max_p = alloc["max_payout"]
                    min_cls = "alloc-v alloc-v-pos" if min_p >= alloc["total_cost"] else "alloc-v"
                    st.markdown(
                        f'<div class="alloc-summary">'
                        f'<div><div class="alloc-k">合計投資</div><div class="alloc-v">¥{alloc["total_cost"]:,}</div></div>'
                        f'<div><div class="alloc-k">最低払戻</div><div class="{min_cls}">¥{min_p:,}</div></div>'
                        f'<div><div class="alloc-k">最大払戻</div><div class="alloc-v alloc-v-pos">¥{max_p:,}</div></div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                    # テレボート打ち込み用カンペ
                    f_lines = format_formation_lines([r["comb"] for r in alloc["rows"]])
                    st.markdown(
                        f'<div class="kanpe-box">'
                        f'<span style="font-size:11px;color:#5EEAD4;font-weight:800;">📝 テレボート投票カンペ（{len(alloc["rows"])}点）</span><br>'
                        f'<b>{" ／ ".join(f_lines)}</b>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                    # 各買い目カード（賭け金＋見込み払戻つき）
                    for row in alloc["rows"]:
                        b1, b2, b3 = row["comb"]
                        det = row.get("detail", {})
                        m_prob = det.get("market_prob", 0.0)
                        v_ratio = det.get("value_ratio", 1.0)
                        edge_pct = (row["prob"] - m_prob) * 100
                        tag = det.get("tag", "")

                        if row["ev"] >= 1.1:
                            card_cls = "bet-card bet-card-ev"
                            badge_cls = "ev-badge ev-high"
                        elif tag == "売れすぎ注意":
                            card_cls = "bet-card bet-card-trap"
                            badge_cls = "ev-badge ev-trap"
                        else:
                            card_cls = "bet-card"
                            badge_cls = "ev-badge ev-mid"

                        dist_html = (
                            f'<div class="dist-tag">割安 {v_ratio:.2f}倍 (+{edge_pct:.1f}%)</div>'
                            if (row["ev"] >= 1.1 and edge_pct > 0) else ""
                        )
                        pay_cls = "payout-ng" if row["is_torigami"] else "payout-ok"
                        tg_txt = " ⚠️トリガミ" if row["is_torigami"] else ""

                        st.markdown(
                            f'<div class="{card_cls}">'
                            f'<div class="bet-row-main">'
                            f'<div>{combo_html(b1, b2, b3)}{dist_html}</div>'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{row["odd"]:.1f}倍</span>'
                            f'<span class="{badge_cls}">EV {row["ev"]:.2f}</span>'
                            f'<div class="bet-prob">AI {row["prob"]*100:.1f}% / 市場 {m_prob*100:.1f}%</div>'
                            f'</div></div>'
                            f'<div class="bet-row-alloc">'
                            f'<span class="stake-pill">賭け金 ¥{row["stake"]:,}</span>'
                            f'<span class="{pay_cls}">的中時 ¥{row["payout"]:,}（{row["profit"]:+,}円）{tg_txt}</span>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )

                    st.link_button(
                        "🚤 公式サイト（テレボート）へ移動する",
                        "https://www.boatrace.jp/",
                        use_container_width=True,
                    )

                if traps:
                    st.markdown(
                        '<div class="sec-label"><span>⚠️ 売れすぎ注意（買わない方がいい罠）</span><span class="sec-sub">オッズ安すぎ</span></div>',
                        unsafe_allow_html=True,
                    )
                    for t in traps:
                        b1, b2, b3 = t["comb"]
                        st.markdown(
                            f'<div class="bet-card bet-card-trap">'
                            f'<div class="bet-row-main">'
                            f'{combo_html(b1, b2, b3)}'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{t["odd"]:.1f}倍</span>'
                            f'<span class="ev-badge ev-trap">EV {t["ev"]:.2f}</span>'
                            f'<div class="bet-prob">市場 {t["market_prob"]*100:.1f}% vs AI {t["prob"]*100:.1f}%</div>'
                            f'</div></div></div>',
                            unsafe_allow_html=True,
                        )
            else:
                st.markdown(
                    '<div class="empty-box">オッズ未発売のため、自動・資金配分はオッズ公開後に使えます。<br>下にAI確率上位6点を表示しています。</div>',
                    unsafe_allow_html=True,
                )
                for (b1, b2, b3), prob in top_prob:
                    st.markdown(
                        f'<div class="bet-card"><div class="bet-row-main">'
                        f'{combo_html(b1, b2, b3)}'
                        f'<div class="bet-prob">AI確率 <b>{prob*100:.2f}%</b></div>'
                        f'</div></div>',
                        unsafe_allow_html=True,
                    )

        # --- タブ3：Gemini 展開推理 ---
        if tab_ai is not None:
            with tab_ai:
                st.markdown(
                    '<div class="sec-label"><span>🤖 Gemini 展開＆勝負度レポート</span><span class="sec-sub">プロ視点解説</span></div>',
                    unsafe_allow_html=True,
                )
                st.markdown(res["ai_report"])


# ============================================================
# モード2：📊 答え合わせ ＆ 自律学習
# ============================================================
elif active_mode == "backtest":
    bt_picked_date = st.session_state.get("bt_date", today_jst)
    bt_date_str = bt_picked_date.strftime("%Y%m%d")
    bt_live_places = fetch_active_places(bt_date_str)

    if bt_live_places:
        st.markdown(
            f'<div class="panel-label"><span>① 答え合わせする場（{len(bt_live_places)}場開催）</span>'
            f'<span class="panel-sub">{bt_picked_date.strftime("%m/%d")}</span></div>',
            unsafe_allow_html=True,
        )
        bt_pool = bt_live_places
        if st.session_state["bt_selected_place"] not in bt_pool:
            st.session_state["bt_selected_place"] = bt_pool[0]
    else:
        st.markdown(
            '<div class="panel-label"><span>① 答え合わせする場を選ぶ</span><span class="panel-sub">人気場</span></div>',
            unsafe_allow_html=True,
        )
        bt_pool = POPULAR_PLACES

    bt_place = pick_chips(
        "検証場",
        bt_pool,
        st.session_state["bt_selected_place"],
        key=f"chips_bt_place_{bt_date_str}",
    )
    st.session_state["bt_selected_place"] = bt_place

    bc1, bc2 = st.columns(2)
    with bc1:
        new_bt_date = st.date_input("開催日", value=bt_picked_date, key="bt_date")
        bt_date_str = new_bt_date.strftime("%Y%m%d")
    with bc2:
        bt_manual_idx = place_names.index(st.session_state["bt_selected_place"])
        bt_manual = st.selectbox(
            "全24場から選ぶ",
            place_names,
            index=bt_manual_idx,
            format_func=lambda p: f"{boat_ai.PLACES[p]} {p}",
            key="bt_manual_place",
        )
        if bt_manual != st.session_state["bt_selected_place"]:
            st.session_state["bt_selected_place"] = bt_manual
            bt_place = bt_manual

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

    stop_on_unfinished = st.toggle("未終了レースが出たら自動ストップ", value=True)

    bt_run = st.button(
        f"📊 {bt_place} {start_r}R〜{end_r}R を答え合わせする",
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

        for idx_r, rno in enumerate(target_races, start=1):
            status.info(f"{bt_place} {rno}R を取得中… ({idx_r}/{total_targets})")
            try:
                ev_res = boat_ai.evaluate_race(
                    bt_date_str, jcd, bt_place, rno, bet_unit=100, weights=ai_weights
                )
                if ev_res.get("finished"):
                    rows.append(ev_res)
                else:
                    errors.append(f"{rno}R: {ev_res.get('reason', '未終了')}")
                    if stop_on_unfinished:
                        break
            except Exception as e:
                errors.append(f"{rno}R エラー: {e}")
            prog.progress(idx_r / total_targets)
            time.sleep(0.4)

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
        st.session_state.pop("learn_preview", None)

    bt = st.session_state.get("backtest_result")
    if not bt:
        st.markdown(
            '<div class="guide-card">'
            '<div class="guide-title">📊 答え合わせ＆自律学習</div>'
            '<div class="guide-step"><b>1.</b> 終わったレースをまとめて集計して回収率をチェック</div>'
            '<div class="guide-step"><b>2.</b> 結果の下に出る「🧠 AIを自律学習させる」を押すだけ</div>'
            '<div class="guide-step"><b>3.</b> 実際の着順からAIが自分で配点を賢く直します</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        rows = bt["rows"]
        errors = bt.get("errors", [])
        d_fmt = f"{bt['date_str'][:4]}.{bt['date_str'][4:6]}.{bt['date_str'][6:]}"

        if not rows:
            err_detail = "<br>".join(errors[:3]) if errors else ""
            st.markdown(
                f'<div class="empty-box">{bt["place"]} {bt["start_r"]}R〜{bt["end_r"]}R（{d_fmt}）の終了済みレースを取得できませんでした。<br>'
                f'<span style="font-size:11.5px;color:#F87171;">{err_detail}</span></div>',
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
                f'<div class="race-hero-name">{bt["place"]} {first_r}R〜{last_r}R 結果</div>'
                f'<div class="race-hero-date">{d_fmt}</div>'
                f'</div>'
                f'<div class="race-hero-sub">{rows[0].get("title", "")}</div>'
                f'<div class="chip-row">'
                f'<span class="info-chip info-chip-ok">終了済 {total_races}R 集計</span>'
                f'<span class="info-chip">1点 100円換算</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            st.markdown(
                f'<div class="bt-summary-grid">'
                f'<div class="bt-sum-card bt-sum-card-ev">'
                f'<div class="bt-sum-title">💎 お宝厳選（最大4点）</div>'
                f'<div class="bt-sum-roi {ev_cls}">{ev_roi:.1f}%</div>'
                f'<div class="bt-sum-meta">'
                f'的中: <b>{ev_hits}/{ev_bet_races}R</b>（{ev_hit_rate:.1f}%）<br>'
                f'見送り: {total_races - ev_bet_races}R<br>'
                f'投資 ¥{ev_cost:,} → 払戻 ¥{ev_return:,}<br>'
                f'収支: <b class="{ev_cls}">{ev_profit:+,}円</b>'
                f'</div></div>'
                f'<div class="bt-sum-card">'
                f'<div class="bt-sum-title">🎯 的中重視（上位6点）</div>'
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
                '<div class="learn-box">'
                '<div class="learn-title">🧠 自律学習ループ</div>'
                '<div class="learn-text">この結果からAIが弱点を見つけて、イン・モーター・気象の配点を自動で賢くします。</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("🧠 この結果からAIを自律学習させる", use_container_width=True, key="btn_run_learn"):
                records = [r["raw_record"] for r in rows if r.get("raw_record")]
                with st.spinner("最適な配点を計算中..."):
                    st.session_state["learn_preview"] = boat_ai.train_weights_from_races(
                        records, ai_weights
                    )

            lp = st.session_state.get("learn_preview")
            if lp:
                b_m = lp["before"]
                a_m = lp["after"]
                ch_lines = "<br>".join(f"・{c}" for c in lp["changes"])
                st.markdown(
                    f'<div class="note-box">'
                    f'<b>📊 学習シミュレーション（{a_m["total_races"]}R分）</b><br>'
                    f'・お宝厳選 回収率：<b>{b_m["ev_roi"]:.1f}% → {a_m["ev_roi"]:.1f}%</b><br>'
                    f'・的中重視 回収率：<b>{b_m["top_roi"]:.1f}% → {a_m["top_roi"]:.1f}%</b><br><br>'
                    f'<b>🔧 AIが見つけた改善ポイント</b><br>{ch_lines}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                if st.button("✅ この学習結果をAIに保存する", type="primary", use_container_width=True, key="btn_apply_learn"):
                    st.session_state["ai_weights"] = copy.deepcopy(lp["new_weights"])
                    boat_ai.save_weights(st.session_state["ai_weights"])
                    st.session_state.pop("learn_preview", None)
                    st.success("保存しました！次の予想から新しい脳みそで計算します。")
                    time.sleep(0.8)
                    st.rerun()

            st.markdown(
                '<div class="sec-label"><span>📋 レース別の答え合わせ</span><span class="sec-sub">緑の下線が的中</span></div>',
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
                    f'<b style="color:#FDE68A;">お宝厳選</b>'
                    f'<div class="bt-combos">{format_bet_list(r["ev_bets"], winning_set)}</div>'
                    f'</div>'
                    f'{ev_pill}'
                    f'</div>'
                    f'<div class="bt-strat-row">'
                    f'<div style="min-width:0;">'
                    f'<b style="color:#5EEAD4;">的中重視6点</b>'
                    f'<div class="bt-combos">{format_bet_list(r["top_bets"], winning_set)}</div>'
                    f'</div>'
                    f'{top_pill}'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


# ============================================================
# モード3：🧠 AI脳みそ管理
# ============================================================
else:
    st.markdown(
        f'<div class="race-hero">'
        f'<div class="race-hero-top">'
        f'<div class="race-hero-name">🧠 AI 脳みそステータス</div>'
        f'<div class="race-hero-date">更新: {ai_weights.get("last_updated") or "初期状態"}</div>'
        f'</div>'
        f'<div class="race-hero-sub">答え合わせの自律学習で調整された、今のAIの重視バランスです。</div>'
        f'<div class="chip-row">'
        f'<span class="info-chip info-chip-ok">累計学習レース：{ai_weights.get("trained_races", 0)}R</span>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    for key, label in boat_ai.WEIGHT_LABELS.items():
        val = ai_weights[key]
        default_val = boat_ai.DEFAULT_WEIGHTS[key]
        lo, hi = boat_ai.WEIGHT_BOUNDS[key]
        pct = int((val - lo) / max(hi - lo, 0.01) * 100)
        diff = val - default_val
        diff_txt = f"（基準比 {diff:+.2f}）" if abs(diff) >= 0.01 else "（初期値）"
        st.markdown(
            f'<div class="wt-racer">'
            f'<div class="wt-racer-top">'
            f'<div class="racer-name" style="font-size:13.5px;">{label}</div>'
            f'<div class="prob-val" style="font-size:15.5px;">{val:.2f} <span class="score-sub">{diff_txt}</span></div>'
            f'</div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%;"></div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="sec-label"><span>💾 脳みそのバックアップ ＆ 復元</span><span class="sec-sub">初期化対策</span></div>',
        unsafe_allow_html=True,
    )
    c_dl, c_rst = st.columns(2)
    with c_dl:
        weights_json = json.dumps(ai_weights, ensure_ascii=False, indent=2)
        st.download_button(
            "💾 学習データを保存",
            data=weights_json,
            file_name="ai_weights.json",
            mime="application/json",
            use_container_width=True,
        )
    with c_rst:
        if st.button("🔄 初期設定に戻す", use_container_width=True, key="btn_reset_weights"):
            st.session_state["ai_weights"] = copy.deepcopy(boat_ai.DEFAULT_WEIGHTS)
            boat_ai.save_weights(st.session_state["ai_weights"])
            st.success("初期設定に戻しました。")
            time.sleep(0.5)
            st.rerun()

    uploaded = st.file_uploader("保存した ai_weights.json を読み込む", type=["json"])
    if uploaded is not None:
        try:
            loaded = json.load(uploaded)
            st.session_state["ai_weights"] = boat_ai.sanitize_weights(loaded)
            boat_ai.save_weights(st.session_state["ai_weights"])
            st.success("学習データを復元しました！")
            time.sleep(0.5)
            st.rerun()
        except Exception as e:
            st.error(f"ファイルの読み込みに失敗しました：{e}")
