import datetime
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
/* Streamlit標準の不要なUIを消してアプリ化 */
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

/* ブランドヘッダー */
.brand-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 2px 14px 2px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    margin-bottom: 16px;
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

/* ボタンデザイン */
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

/* タブの見た目を洗練 */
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

/* レースサマリーヘッダー */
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

/* セクションラベル */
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

/* 艇番バッジ */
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

/* 6艇カード */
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

/* 買い目カード */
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

/* 注意点・AIパネル */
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

if "race_no" not in st.session_state:
    st.session_state["race_no"] = 1


def go_prev_race():
    if st.session_state["race_no"] > 1:
        st.session_state["race_no"] -= 1


def go_next_race():
    if st.session_state["race_no"] < 12:
        st.session_state["race_no"] += 1


# 開催場・レース選択
place_names = list(boat_ai.PLACES.keys())
place_labels = [f"{boat_ai.PLACES[p]}  {p}" for p in place_names]

c1, c2 = st.columns([3, 2])
with c1:
    selected_label = st.selectbox("開催場", place_labels, index=3)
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
    today_jst = datetime.datetime.now(JST).date()
    picked_date = st.date_input("開催日", value=today_jst)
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

# 解析結果の表示
res = st.session_state.get("last_result")
if res:
    data = res["data"]
    ranked = res["ranked"]
    notes = res["notes"]
    top_prob = res["top_prob"]
    ev_list = res["ev_list"]
    odds_map = res["odds_map"]
    raw_by_boat = {b["boat"]: b for b in data["boats"]}

    # レース概要カード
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

    # 3タブ構成でスッキリ表示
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
