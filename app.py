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

# 起動時に自律学習パラメータを読み込む
if "ai_weights" not in st.session_state:
    st.session_state["ai_weights"] = boat_ai.load_weights()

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
    letter-spacing: 0.08em;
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
.bet-card-trap {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.11) 0%, #131C31 75%);
    border: 1px solid rgba(239, 68, 68, 0.4);
}
.bet-odds { font-size: 16px; font-weight: 800; color: #F8FAFC; }
.bet-prob { font-size: 11px; color: #94A3B8; margin-top: 2px; }
.ev-badge {
    display: inline-block; font-size: 11px; font-weight: 800;
    padding: 2px 8px; border-radius: 6px; margin-left: 6px;
}
.ev-high { background: #F59E0B; color: #0F172A; }
.ev-mid { background: rgba(148, 163, 184, 0.18); color: #CBD5E1; }
.ev-trap { background: rgba(239, 68, 68, 0.22); color: #FCA5A5; }
.dist-tag {
    display: inline-block; font-size: 10px; font-weight: 800;
    padding: 1px 6px; border-radius: 4px; margin-top: 3px;
    background: rgba(16, 185, 129, 0.18); color: #6EE7B7;
}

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

.learn-box {
    background: linear-gradient(135deg, rgba(56, 189, 248, 0.12) 0%, #131C31 70%);
    border: 1px solid rgba(56, 189, 248, 0.4);
    border-radius: 14px;
    padding: 14px 16px;
    margin: 14px 0;
}
.learn-title {
    font-size: 14px;
    font-weight: 800;
    color: #7DD3FC;
    margin-bottom: 6px;
}
.learn-text {
    font-size: 12.5px;
    color: #CBD5E1;
    line-height: 1.65;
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


ai_weights = st.session_state["ai_weights"]
trained_n = ai_weights.get("trained_races", 0)
brain_tag = f"V3 · 学習済 {trained_n}R" if trained_n > 0 else "V3 · 気象・歪み・自律学習"

# ブランドヘッダー
st.markdown(
    f'<div class="brand-bar">'
    f'<div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
    f'<div class="brand-tag">{brain_tag}</div>'
    f'</div>',
    unsafe_allow_html=True,
)

# モード切り替え
mode = st.radio(
    "モード切替",
    ["1レース解析", "一括検証＆学習", "AI脳みそ管理"],
    horizontal=True,
    label_visibility="collapsed",
)

place_names = list(boat_ai.PLACES.keys())
place_labels = [f"{boat_ai.PLACES[p]}  {p}" for p in place_names]
today_jst = datetime.datetime.now(JST).date()


# ============================================================
# モード1：1レース解析（気象補正＋オッズ歪み分析＋Gemini推理）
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
        with st.spinner(f"{place} {race}R の公式データ・気象・オッズを取得中..."):
            try:
                data = boat_ai.parse_racelist(date_str, jcd, race)
                data["place"] = place
            except Exception as e:
                st.error(f"出走表を取得できませんでした：{e}")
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
            with st.spinner("Gemini AI が気象・オッズ歪み・展開を解析中..."):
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
    if res:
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
            tab_bet, tab_rank, tab_ai = st.tabs(["買い目・歪み分析", "6艇スコア", "AI展開推理"])
        else:
            tab_bet, tab_rank = st.tabs(["買い目・歪み分析", "6艇スコア"])
            tab_ai = None

        with tab_bet:
            st.markdown(
                '<div class="sec-label"><span>VALUE PICKS（市場の歪み＆お宝厳選）</span><span>確率3%↑ / EV 1.1↑</span></div>',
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
                            f'<div class="dist-tag">市場より割安 {v_ratio:.2f}倍（歪み +{edge_pct:.1f}%）</div>'
                            if edge_pct > 0 else ""
                        )
                        st.markdown(
                            f'<div class="bet-card bet-card-ev">'
                            f'<div>{combo_html(b1, b2, b3)}{dist_html}</div>'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{odd:.1f}倍</span>'
                            f'<span class="ev-badge ev-high">EV {ev:.2f}</span>'
                            f'<div class="bet-prob">AI {prob*100:.1f}% vs 市場 {m_prob*100:.1f}%</div>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.markdown(
                        '<div class="empty-box">厳選条件（確率3%↑ ＆ EV 1.1↑）を満たすお宝買い目はありません。<br>見送り（ケン）または本線絞り推奨です。</div>',
                        unsafe_allow_html=True,
                    )

                if traps:
                    st.markdown(
                        '<div class="sec-label"><span>⚠️ 売れすぎ注意（オッズ安すぎの罠）</span><span>買うと損しやすい人気目</span></div>',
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
                            f'<div class="bet-prob">市場 {t["market_prob"]*100:.1f}% に比べ AI {t["prob"]*100:.1f}%</div>'
                            f'</div></div>',
                            unsafe_allow_html=True,
                        )
            else:
                st.markdown(
                    '<div class="empty-box">オッズ未発売または取得不可のため、期待値・歪み分析はスキップされました。</div>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                '<div class="sec-label"><span>TOP PROBABILITY（的中重視6点）</span><span>スジ連動反映</span></div>',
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
                '<div class="sec-label"><span>AI POWER RANKING</span><span>勝率・気象＆直前補正済</span></div>',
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
                    '<div class="sec-label"><span>GEMINI RACE ANALYSIS</span><span>気象・歪み・勝負度判定</span></div>',
                    unsafe_allow_html=True,
                )
                with st.container():
                    st.markdown(res["ai_report"])


# ============================================================
# モード2：終了レース一括検証 ＆ 自律学習ループ
# ============================================================
elif mode == "一括検証＆学習":
    bc1, bc2 = st.columns([3, 2])
    with bc1:
        bt_label = st.selectbox("開催場", place_labels, index=23, key="bt_place")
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

    stop_on_unfinished = st.toggle("未終了レースが出たら自動ストップ", value=True)
    st.caption("1レースずつ安定取得（25秒待機＋自動リトライ）し、答え合わせ後にAIを自律学習できます。")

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
                f'<span class="info-chip">気象＋歪み基準</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            st.markdown(
                f'<div class="bt-summary-grid">'
                f'<div class="bt-sum-card bt-sum-card-ev">'
                f'<div class="bt-sum-title">お宝歪み厳選（最大4点）</div>'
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

            # 自律学習ループパネル
            st.markdown(
                '<div class="learn-box">'
                '<div class="learn-title">🧠 自律学習ループ（答え合わせからAIを自動で賢くする）</div>'
                '<div class="learn-text">今とった終了レースの結果をもとに、「インの強さ・モーター・風波・スタート」などの配点を自動で微調整します。</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("🧠 この結果からAIを自律学習させる", use_container_width=True, key="btn_run_learn"):
                records = [r["raw_record"] for r in rows if r.get("raw_record")]
                with st.spinner("過去の着順とオッズから最適な配点を計算中..."):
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
                    f'<b>📊 学習シミュレーション結果（{a_m["total_races"]}R分）</b><br>'
                    f'・お宝厳選 回収率：<b>{b_m["ev_roi"]:.1f}% → {a_m["ev_roi"]:.1f}%</b><br>'
                    f'・的中重視 回収率：<b>{b_m["top_roi"]:.1f}% → {a_m["top_roi"]:.1f}%</b><br>'
                    f'・予測精度スコア：<b>{b_m["avg_log_prob"]:.3f} → {a_m["avg_log_prob"]:.3f}</b>（高いほど優秀）<br><br>'
                    f'<b>🔧 AIが見つけた改善ポイント</b><br>{ch_lines}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                if st.button("✅ この学習結果をAIに適用して保存する", type="primary", use_container_width=True, key="btn_apply_learn"):
                    st.session_state["ai_weights"] = copy.deepcopy(lp["new_weights"])
                    boat_ai.save_weights(st.session_state["ai_weights"])
                    st.session_state.pop("learn_preview", None)
                    st.success("学習結果を適用しました！次の「1レース解析」から新しい脳みそで予想します。")
                    time.sleep(0.8)
                    st.rerun()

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
                    f'<b style="color:#FCD34D;">お宝歪み厳選</b>'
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


# ============================================================
# モード3：AI脳みそ管理（学習パラメータ確認・保存・復元）
# ============================================================
else:
    st.markdown(
        f'<div class="race-hero">'
        f'<div class="race-hero-top">'
        f'<div class="race-hero-name">AI 脳みそステータス</div>'
        f'<div class="race-hero-date">最終更新: {ai_weights.get("last_updated") or "初期状態"}</div>'
        f'</div>'
        f'<div class="race-hero-sub">一括検証の自律学習で調整された配点バランスです（基準値は 1.00 / 絞り具合は 14.50）。</div>'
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
            f'<div class="racer-name" style="font-size:13.5px;">{label}</div>'
            f'<div class="prob-val" style="font-size:15px;">{val:.2f} <span class="score-sub">{diff_txt}</span></div>'
            f'</div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%;"></div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="sec-label"><span>学習データのバックアップ ＆ 復元</span><span>クラウド再起動対策</span></div>',
        unsafe_allow_html=True,
    )
    st.caption("Streamlit Cloudはしばらく使わないと自動で電源が落ちて記憶が初期化されることがあります。賢くなった脳みそは下に保存しておけます。")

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
        if st.button("🔄 初期設定にリセット", use_container_width=True, key="btn_reset_weights"):
            st.session_state["ai_weights"] = copy.deepcopy(boat_ai.DEFAULT_WEIGHTS)
            boat_ai.save_weights(st.session_state["ai_weights"])
            st.success("初期設定に戻しました。")
            time.sleep(0.5)
            st.rerun()

    uploaded = st.file_uploader("保存しておいた ai_weights.json を読み込む", type=["json"])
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
