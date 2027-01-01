import copy
import datetime
import json
import os
import time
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
if "race_no" not in st.session_state:
    st.session_state["race_no"] = 1

place_names = list(boat_ai.PLACES.keys())
place_label_map = {p: f"{boat_ai.PLACES[p]}  {p}" for p in place_names}
place_labels = [place_label_map[p] for p in place_names]
POPULAR_PLACES = ["大村", "住之江", "平和島", "戸田", "蒲郡", "福岡"]

if "single_place" not in st.session_state:
    st.session_state["single_place"] = place_label_map["大村"]
if "bt_place" not in st.session_state:
    st.session_state["bt_place"] = place_label_map["大村"]

# 競艇公式6色
BOAT_STYLE = {
    1: ("#F8FAFC", "#0F172A", "#CBD5E1"),
    2: ("#1E293B", "#F8FAFC", "#64748B"),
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
    max-width: 720px;
}

/* ヘッダー */
.brand-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 2px 12px 2px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.22);
    margin-bottom: 14px;
}
.brand-title {
    font-size: 22px;
    font-weight: 900;
    letter-spacing: 0.05em;
    color: #F8FAFC;
}
.brand-accent { color: #38BDF8; }
.brand-tag {
    font-size: 11px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.16);
    color: #BAE6FD;
    border: 1px solid rgba(56, 189, 248, 0.4);
}

/* ボタン全般を見やすくクッキリ */
.stButton > button {
    border-radius: 10px;
    font-weight: 700;
    font-size: 13.5px;
    min-height: 40px;
    background-color: #1A2742;
    color: #E2E8F0;
    border: 1px solid rgba(148, 163, 184, 0.32);
    transition: all 0.15s ease;
}
.stButton > button:hover {
    background-color: #243559;
    border-color: rgba(56, 189, 248, 0.6);
    color: #FFFFFF;
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #0284C7 0%, #2563EB 100%);
    color: #FFFFFF;
    border: 1px solid rgba(125, 211, 252, 0.5);
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.35);
}
.stButton > button[kind="primary"]:hover {
    filter: brightness(1.1);
}

/* 入力ボックスの視認性アップ */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
    background-color: #16223A !important;
    border-color: rgba(148, 163, 184, 0.35) !important;
    color: #F8FAFC !important;
    border-radius: 10px !important;
}

/* セクション見出し */
.panel-label {
    font-size: 12px;
    font-weight: 800;
    color: #93C5FD;
    margin: 12px 0 6px 2px;
    letter-spacing: 0.04em;
}
.sec-label {
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.05em;
    color: #CBD5E1;
    margin: 16px 0 8px 2px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.sec-sub {
    font-size: 11px;
    color: #94A3B8;
    font-weight: 600;
}

/* かんたんガイド */
.guide-card {
    background: #131E34;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
    padding: 16px 18px;
    margin-top: 16px;
}
.guide-title {
    font-size: 14px;
    font-weight: 800;
    color: #F8FAFC;
    margin-bottom: 10px;
}
.guide-step {
    font-size: 13px;
    color: #CBD5E1;
    line-height: 1.75;
    margin-bottom: 4px;
}
.guide-step b { color: #38BDF8; }

/* タブ */
.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: #131E34;
    padding: 5px;
    border-radius: 12px;
    border: 1px solid rgba(148, 163, 184, 0.22);
}
.stTabs [data-baseweb="tab"] {
    flex: 1;
    border-radius: 8px;
    padding: 9px 10px;
    font-size: 13.5px;
    font-weight: 700;
    color: #94A3B8;
    justify-content: center;
}
.stTabs [aria-selected="true"] {
    background: #243559 !important;
    color: #FFFFFF !important;
}
.stTabs [data-baseweb="tab-highlight"] { display: none; }

/* レースヘッダー＆結論カード */
.race-hero {
    background: linear-gradient(180deg, #192845 0%, #131E34 100%);
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 14px;
    padding: 15px 17px;
    margin: 14px 0 12px 0;
}
.race-hero-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
}
.race-hero-name {
    font-size: 21px;
    font-weight: 900;
    color: #FFFFFF;
}
.race-hero-date {
    font-size: 12.5px;
    color: #CBD5E1;
    font-weight: 700;
}
.race-hero-sub {
    font-size: 12.5px;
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
    font-size: 11.5px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 6px;
    background: rgba(148, 163, 184, 0.16);
    color: #E2E8F0;
    border: 1px solid rgba(148, 163, 184, 0.24);
}
.info-chip-ok {
    background: rgba(16, 185, 129, 0.18);
    color: #6EE7B7;
    border-color: rgba(16, 185, 129, 0.4);
}
.info-chip-warn {
    background: rgba(245, 158, 11, 0.18);
    color: #FDE68A;
    border-color: rgba(245, 158, 11, 0.4);
}
.info-chip-boost {
    background: rgba(56, 189, 248, 0.2);
    color: #BAE6FD;
    border-color: rgba(56, 189, 248, 0.45);
}

/* 結論ファーストカード */
.verdict-card {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.16) 0%, #16223A 65%);
    border: 1.5px solid rgba(245, 158, 11, 0.55);
    border-radius: 14px;
    padding: 15px 16px;
    margin-bottom: 14px;
}
.verdict-title {
    font-size: 12px;
    font-weight: 800;
    color: #FCD34D;
    letter-spacing: 0.05em;
    margin-bottom: 8px;
}
.verdict-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 7px 0;
    border-top: 1px solid rgba(148, 163, 184, 0.16);
}
.verdict-row:first-of-type {
    border-top: none;
    padding-top: 2px;
}
.verdict-label {
    font-size: 12px;
    font-weight: 700;
    color: #CBD5E1;
}
.verdict-val {
    font-size: 14px;
    font-weight: 800;
    color: #FFFFFF;
}

/* 艇番バッジ */
.boat-badge {
    display: inline-flex; align-items: center; justify-content: center;
    width: 30px; height: 30px; border-radius: 8px; font-weight: 900;
    font-size: 15px; line-height: 1; flex-shrink: 0;
    box-shadow: 0 2px 6px rgba(0,0,0,0.35);
}
.boat-badge-sm {
    display: inline-flex; align-items: center; justify-content: center;
    width: 26px; height: 26px; border-radius: 6px; font-weight: 900;
    font-size: 13.5px; line-height: 1;
}

/* 選手カード */
.racer-card {
    background: #16223A;
    border: 1px solid rgba(148, 163, 184, 0.24);
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 9px;
}
.racer-card-top1 {
    border-color: rgba(56, 189, 248, 0.6);
    background: linear-gradient(135deg, #1C2F52 0%, #16223A 100%);
}
.racer-top {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.racer-left {
    display: flex; align-items: center; gap: 10px; min-width: 0;
}
.rank-num {
    font-size: 13px; font-weight: 900; color: #94A3B8; width: 20px; text-align: center;
}
.rank-num-1 { color: #38BDF8; }
.racer-name {
    font-size: 15.5px; font-weight: 800; color: #FFFFFF;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.class-tag {
    font-size: 10.5px; font-weight: 800; padding: 2px 6px; border-radius: 4px;
    background: rgba(148, 163, 184, 0.22); color: #E2E8F0; margin-left: 6px;
    vertical-align: middle;
}
.class-a1 { background: rgba(245, 158, 11, 0.25); color: #FDE68A; }
.boost-dot {
    font-size: 11px; font-weight: 800; color: #38BDF8; margin-left: 5px;
}
.prob-val { font-size: 19px; font-weight: 900; color: #FFFFFF; line-height: 1.1; }
.score-sub { font-size: 11.5px; color: #94A3B8; font-weight: 600; }

.bar-track {
    width: 100%; height: 5px; border-radius: 999px;
    background: rgba(148, 163, 184, 0.2); margin: 9px 0 8px 0; overflow: hidden;
}
.bar-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #38BDF8 0%, #3B82F6 100%);
}
.metrics-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px;
    font-size: 12px; color: #CBD5E1;
}
.metrics-grid b { color: #FFFFFF; font-weight: 800; }

/* 買い目カード */
.bet-card {
    background: #16223A;
    border: 1px solid rgba(148, 163, 184, 0.24);
    border-radius: 12px;
    padding: 12px 15px;
    margin-bottom: 9px;
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
}
.bet-card-ev {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.16) 0%, #16223A 75%);
    border: 1.5px solid rgba(245, 158, 11, 0.55);
}
.bet-card-trap {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.14) 0%, #16223A 75%);
    border: 1px solid rgba(239, 68, 68, 0.45);
}
.bet-odds { font-size: 17px; font-weight: 900; color: #FFFFFF; }
.bet-prob { font-size: 12px; color: #CBD5E1; margin-top: 3px; }
.ev-badge {
    display: inline-block; font-size: 11.5px; font-weight: 900;
    padding: 2px 8px; border-radius: 6px; margin-left: 6px;
}
.ev-high { background: #F59E0B; color: #0F172A; }
.ev-mid { background: rgba(148, 163, 184, 0.24); color: #E2E8F0; }
.ev-trap { background: rgba(239, 68, 68, 0.26); color: #FECACA; }
.dist-tag {
    display: inline-block; font-size: 11px; font-weight: 800;
    padding: 2px 7px; border-radius: 5px; margin-top: 4px;
    background: rgba(16, 185, 129, 0.22); color: #6EE7B7;
}

/* バックテストカード */
.bt-summary-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
    margin: 12px 0 14px 0;
}
.bt-sum-card {
    background: #16223A;
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 14px;
    padding: 14px 15px;
}
.bt-sum-card-ev {
    border-color: rgba(245, 158, 11, 0.55);
}
.bt-sum-title {
    font-size: 12px;
    font-weight: 800;
    color: #CBD5E1;
    margin-bottom: 6px;
}
.bt-sum-roi {
    font-size: 26px;
    font-weight: 900;
    line-height: 1.1;
}
.bt-pos { color: #34D399; }
.bt-neg { color: #F87171; }
.bt-flat { color: #F8FAFC; }
.bt-sum-meta {
    font-size: 12px;
    color: #E2E8F0;
    margin-top: 8px;
    line-height: 1.65;
}
.bt-race-card {
    background: #16223A;
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 9px;
}
.bt-race-card-hit {
    border-color: rgba(52, 211, 153, 0.6);
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.14) 0%, #16223A 70%);
}
.bt-race-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
}
.bt-race-no {
    font-size: 16px;
    font-weight: 900;
    color: #FFFFFF;
    min-width: 36px;
}
.bt-payout {
    font-size: 15px;
    font-weight: 900;
    color: #FCD34D;
}
.bt-strat-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
    font-size: 12.5px;
    padding-top: 7px;
    border-top: 1px solid rgba(148, 163, 184, 0.15);
    margin-top: 7px;
}
.bt-pill {
    display: inline-block;
    font-size: 11.5px;
    font-weight: 800;
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
}
.bt-pill-hit { background: rgba(16, 185, 129, 0.25); color: #6EE7B7; }
.bt-pill-miss { background: rgba(148, 163, 184, 0.2); color: #CBD5E1; }
.bt-pill-skip { background: rgba(56, 189, 248, 0.16); color: #BAE6FD; }
.bt-combos {
    font-size: 12px;
    color: #CBD5E1;
    margin-top: 3px;
    word-break: break-word;
}
.bt-hit-comb {
    color: #6EE7B7;
    font-weight: 900;
    text-decoration: underline;
}

.learn-box {
    background: linear-gradient(135deg, rgba(56, 189, 248, 0.16) 0%, #16223A 70%);
    border: 1px solid rgba(56, 189, 248, 0.5);
    border-radius: 14px;
    padding: 14px 16px;
    margin: 14px 0 10px 0;
}
.learn-title {
    font-size: 14.5px;
    font-weight: 800;
    color: #BAE6FD;
    margin-bottom: 6px;
}
.learn-text {
    font-size: 13px;
    color: #E2E8F0;
    line-height: 1.65;
}
.note-box {
    background: rgba(56, 189, 248, 0.09);
    border-left: 3.5px solid #38BDF8;
    border-radius: 0 10px 10px 0;
    padding: 11px 14px;
    margin-bottom: 12px;
    font-size: 13px;
    color: #E2E8F0;
    line-height: 1.7;
}
.empty-box {
    background: #16223A;
    border: 1px dashed rgba(148, 163, 184, 0.35);
    border-radius: 12px;
    padding: 18px;
    text-align: center;
    font-size: 13px;
    color: #CBD5E1;
    line-height: 1.65;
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
        f'{boat_badge(b1, True)}<span style="color:#94A3B8;font-weight:800;">-</span>'
        f'{boat_badge(b2, True)}<span style="color:#94A3B8;font-weight:800;">-</span>'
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
brain_tag = f"V3 · 学習済 {trained_n}R" if trained_n > 0 else "V3 · 気象＆歪み分析"

# ブランドヘッダー
st.markdown(
    f'<div class="brand-bar">'
    f'<div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
    f'<div class="brand-tag">{brain_tag}</div>'
    f'</div>',
    unsafe_allow_html=True,
)


# 大きな3つのナビゲーションボタン（リランしても戻らない設計）
def set_mode(m: str):
    st.session_state["active_mode"] = m


nav_c1, nav_c2, nav_c3 = st.columns(3)
with nav_c1:
    st.button(
        "🎯 レース予想",
        on_click=set_mode,
        args=("predict",),
        type="primary" if st.session_state["active_mode"] == "predict" else "secondary",
        use_container_width=True,
    )
with nav_c2:
    st.button(
        "📊 答え合わせ",
        on_click=set_mode,
        args=("backtest",),
        type="primary" if st.session_state["active_mode"] == "backtest" else "secondary",
        use_container_width=True,
    )
with nav_c3:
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
# モード1：🎯 レース予想（ワンタップ操作＋結論ファースト）
# ============================================================
if active_mode == "predict":
    def pick_single_place(p_name: str):
        st.session_state["single_place"] = place_label_map[p_name]

    def pick_race(r_num: int):
        st.session_state["race_no"] = r_num

    st.markdown('<div class="panel-label">① 開催場と日付を選ぶ</div>', unsafe_allow_html=True)

    # 人気場のワンタップボタン
    q_cols = st.columns(len(POPULAR_PLACES))
    cur_place = st.session_state["single_place"].split()[-1]
    for col, p_name in zip(q_cols, POPULAR_PLACES):
        with col:
            st.button(
                p_name,
                key=f"qp_single_{p_name}",
                on_click=pick_single_place,
                args=(p_name,),
                type="primary" if cur_place == p_name else "secondary",
                use_container_width=True,
            )

    c1, c2 = st.columns([3, 2])
    with c1:
        selected_label = st.selectbox(
            "全24場から選ぶ",
            place_labels,
            key="single_place",
            label_visibility="collapsed",
        )
        place = selected_label.split()[-1]
    with c2:
        picked_date = st.date_input(
            "開催日",
            value=today_jst,
            key="single_date",
            label_visibility="collapsed",
        )
        date_str = picked_date.strftime("%Y%m%d")

    st.markdown('<div class="panel-label">② レース番号をワンタップで選ぶ</div>', unsafe_allow_html=True)
    cur_race = st.session_state["race_no"]
    for row_start in (1, 7):
        r_cols = st.columns(6)
        for offset, col in enumerate(r_cols):
            r_num = row_start + offset
            with col:
                st.button(
                    f"{r_num}R",
                    key=f"rbtn_{r_num}",
                    on_click=pick_race,
                    args=(r_num,),
                    type="primary" if cur_race == r_num else "secondary",
                    use_container_width=True,
                )

    race = st.session_state["race_no"]

    # よく使うスイッチは1行でスッキリ表示
    t1, t2 = st.columns(2)
    with t1:
        use_ai = st.toggle("🤖 Gemini 展開推理を使う", value=True)
    with t2:
        use_retry = st.toggle("⏱ 直前情報を2分おき待機", value=False)

    with st.expander("➕ ボーターズ注目艇を追加（必要なときだけ）", expanded=False):
        boaters_labels = st.multiselect(
            "注目艇（評価が高い順にタップ）",
            options=[1, 2, 3, 4, 5, 6],
            format_func=lambda n: f"{n}号艇",
        )

    st.markdown("<div style='height:4px;'></div>", unsafe_allow_html=True)
    run_btn = st.button(
        f"🚀 {place} {race}R を予想する",
        type="primary",
        use_container_width=True,
    )

    if run_btn:
        jcd = boat_ai.PLACES[place]
        with st.spinner(f"{place} {race}R の公式データ・気象・オッズを取得中..."):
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
            '<div class="guide-title">⚡ かんたん使い方（3ステップ）</div>'
            '<div class="guide-step"><b>1.</b> 上のボタンで「開催場」と「レース番号」をタップ</div>'
            '<div class="guide-step"><b>2.</b> 青い「予想する」ボタンを押すだけ</div>'
            '<div class="guide-step"><b>3.</b> 結果のいちばん上に<b>「本命・お宝買い目」の結論</b>が大きく出ます</div>'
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

        # 開催・気象バッジ
        chips = []
        if data.get("beforeinfo_updated"):
            chips.append('<span class="info-chip info-chip-ok">直前情報 反映済</span>')
        else:
            chips.append('<span class="info-chip info-chip-warn">出走表のみ（直前未更新）</span>')
        for k, v in data.get("weather", {}).items():
            if any(w in k for w in ("風速", "風向", "波高", "天候", "気温")) and k != "風向コード":
                chips.append(f'<span class="info-chip">{k} {v}</span>')
        if res["boaters"]:
            b_txt = " › ".join(f"{n}号艇" for n in res["boaters"])
            chips.append(f'<span class="info-chip info-chip-boost">注目 {b_txt}</span>')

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

        # 結論ファーストカード（まずここだけ見ればOK）
        top1 = ranked[0] if ranked else None
        if ev_list:
            ev_summary = " / ".join(f"{c[0]}-{c[1]}-{c[2]}（{o:.1f}倍）" for c, _, o, _ in ev_list[:3])
        elif odds_map:
            ev_summary = "お宝なし → 見送り（ケン）推奨"
        else:
            ev_summary = "オッズ未発売"

        main_summary = " / ".join(f"{c[0]}-{c[1]}-{c[2]}" for c, _ in top_prob[:3])
        top1_html = (
            f'{boat_badge(top1["boat"], True)} <span style="margin-left:4px;">{top1["name"]}（勝率 {top1["win_prob"]*100:.1f}%）</span>'
            if top1 else "-"
        )
        st.markdown(
            f'<div class="verdict-card">'
            f'<div class="verdict-title">⚡ まずは結論（ここだけ見ればOK）</div>'
            f'<div class="verdict-row">'
            f'<span class="verdict-label">AI本命 1着</span>'
            f'<span class="verdict-val" style="display:flex;align-items:center;">{top1_html}</span>'
            f'</div>'
            f'<div class="verdict-row">'
            f'<span class="verdict-label">お宝イチオシ</span>'
            f'<span class="verdict-val" style="color:#FDE68A;">{ev_summary}</span>'
            f'</div>'
            f'<div class="verdict-row">'
            f'<span class="verdict-label">的中本線 TOP3</span>'
            f'<span class="verdict-val">{main_summary}</span>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if notes:
            note_lines = "<br>".join(f"・{n}" for n in notes)
            st.markdown(f'<div class="note-box">{note_lines}</div>', unsafe_allow_html=True)

        if res["use_ai"]:
            tab_bet, tab_rank, tab_ai = st.tabs(["💰 買い目・歪み", "🚤 6艇スコア", "🤖 AI推理"])
        else:
            tab_bet, tab_rank = st.tabs(["💰 買い目・歪み", "🚤 6艇スコア"])
            tab_ai = None

        with tab_bet:
            st.markdown(
                '<div class="sec-label"><span>💎 お宝厳選（割安＆高期待値）</span><span class="sec-sub">確率3%↑ / EV 1.1↑</span></div>',
                unsafe_allow_html=True,
            )
            if odds_map:
                if ev_list:
                    for (b1, b2, b3), prob, odd, ev in ev_list[:4]:
                        det = detail_map.get((b1, b2, b3), {})
                        m_prob = det.get("market_prob", 0.0)
                        v_ratio = det.get("value_ratio", 1.0)
                        edge_pct = (prob - m_prob) * 100
                        dist_html = (
                            f'<div class="dist-tag">割安 {v_ratio:.2f}倍（歪み +{edge_pct:.1f}%）</div>'
                            if edge_pct > 0 else ""
                        )
                        st.markdown(
                            f'<div class="bet-card bet-card-ev">'
                            f'<div>{combo_html(b1, b2, b3)}{dist_html}</div>'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{odd:.1f}倍</span>'
                            f'<span class="ev-badge ev-high">EV {ev:.2f}</span>'
                            f'<div class="bet-prob">AI {prob*100:.1f}% / 市場 {m_prob*100:.1f}%</div>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.markdown(
                        '<div class="empty-box">お宝条件（確率3%↑ ＆ EV 1.1↑）を満たす買い目はありません。<br>無理に買わず見送り（ケン）推奨です。</div>',
                        unsafe_allow_html=True,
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
                            f'{combo_html(b1, b2, b3)}'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{t["odd"]:.1f}倍</span>'
                            f'<span class="ev-badge ev-trap">EV {t["ev"]:.2f}</span>'
                            f'<div class="bet-prob">市場 {t["market_prob"]*100:.1f}% vs AI {t["prob"]*100:.1f}%</div>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )
            else:
                st.markdown(
                    '<div class="empty-box">オッズ未発売または取得不可のため、期待値・歪み分析はスキップしました。</div>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                '<div class="sec-label"><span>🎯 的中重視（上位6点）</span><span class="sec-sub">スジ連動反映</span></div>',
                unsafe_allow_html=True,
            )
            for (b1, b2, b3), prob in top_prob:
                odd = odds_map.get((b1, b2, b3))
                det = detail_map.get((b1, b2, b3), {})
                if odd:
                    ev = prob * odd
                    tag = det.get("tag", "")
                    if ev >= 1.1:
                        card_cls = "bet-card bet-card-ev"
                        badge_cls = "ev-badge ev-high"
                    elif tag == "売れすぎ注意":
                        card_cls = "bet-card bet-card-trap"
                        badge_cls = "ev-badge ev-trap"
                    else:
                        card_cls = "bet-card"
                        badge_cls = "ev-badge ev-mid"
                    m_txt = f" / 市場 {det['market_prob']*100:.1f}%" if det else ""
                    right_html = (
                        f'<span class="bet-odds">{odd:.1f}倍</span>'
                        f'<span class="{badge_cls}">EV {ev:.2f}</span>'
                        f'<div class="bet-prob">AI {prob*100:.1f}%{m_txt}</div>'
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
                '<div class="sec-label"><span>🚤 6艇パワーランキング</span><span class="sec-sub">気象＆直前補正済</span></div>',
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
                    '<div class="sec-label"><span>🤖 Gemini 展開＆勝負度判定</span><span class="sec-sub">プロ視点レポート</span></div>',
                    unsafe_allow_html=True,
                )
                st.markdown(res["ai_report"])


# ============================================================
# モード2：📊 答え合わせ ＆ 自律学習
# ============================================================
elif active_mode == "backtest":
    def pick_bt_place(p_name: str):
        st.session_state["bt_place"] = place_label_map[p_name]

    st.markdown('<div class="panel-label">① 答え合わせする場と日付を選ぶ</div>', unsafe_allow_html=True)

    q_cols = st.columns(len(POPULAR_PLACES))
    cur_bt_place = st.session_state["bt_place"].split()[-1]
    for col, p_name in zip(q_cols, POPULAR_PLACES):
        with col:
            st.button(
                p_name,
                key=f"qp_bt_{p_name}",
                on_click=pick_bt_place,
                args=(p_name,),
                type="primary" if cur_bt_place == p_name else "secondary",
                use_container_width=True,
            )

    bc1, bc2 = st.columns([3, 2])
    with bc1:
        bt_label = st.selectbox(
            "開催場",
            place_labels,
            key="bt_place",
            label_visibility="collapsed",
        )
        bt_place = bt_label.split()[-1]
    with bc2:
        bt_date = st.date_input(
            "開催日",
            value=today_jst,
            key="bt_date",
            label_visibility="collapsed",
        )
        bt_date_str = bt_date.strftime("%Y%m%d")

    st.markdown('<div class="panel-label">② 検証するレース範囲</div>', unsafe_allow_html=True)
    rc1, rc2 = st.columns(2)
    with rc1:
        start_r = st.selectbox(
            "開始R",
            list(range(1, 13)),
            index=0,
            format_func=lambda x: f"{x}R から",
            key="bt_start_r",
            label_visibility="collapsed",
        )
    with rc2:
        if "bt_end_r" not in st.session_state or st.session_state["bt_end_r"] < start_r:
            st.session_state["bt_end_r"] = 12
        end_r = st.selectbox(
            "終了R",
            list(range(start_r, 13)),
            format_func=lambda x: f"{x}R まで",
            key="bt_end_r",
            label_visibility="collapsed",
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
            '<div class="guide-title">📊 答え合わせ＆自律学習とは？</div>'
            '<div class="guide-step"><b>1.</b> 終わったレースをまとめて取得して、回収率を自動計算します</div>'
            '<div class="guide-step"><b>2.</b> 結果が出たら下の「🧠 AIを自律学習させる」を押すだけ</div>'
            '<div class="guide-step"><b>3.</b> 当たった・外れた傾向から、AIが自分で配点を賢く直します</div>'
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

            # 自律学習ループ
            st.markdown(
                '<div class="learn-box">'
                '<div class="learn-title">🧠 自律学習ループ</div>'
                '<div class="learn-text">この結果からAIが弱点を見つけて、インの強さ・モーター・気象の配点を自動で賢くします。</div>'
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
                    f'<b style="color:#93C5FD;">的中重視6点</b>'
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
        f'<span class="info-chip info-chip-boost">累計学習レース：{ai_weights.get("trained_races", 0)}R</span>'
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
            f'<div class="racer-card">'
            f'<div class="racer-top">'
            f'<div class="racer-name" style="font-size:14px;">{label}</div>'
            f'<div class="prob-val" style="font-size:16px;">{val:.2f} <span class="score-sub">{diff_txt}</span></div>'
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
