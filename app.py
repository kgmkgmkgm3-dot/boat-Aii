import copy
import datetime
import hashlib
import json
import os
import re
import time
import urllib.parse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib
import streamlit as st
import boat_ai
import gemini_analyst

# Streamlit Cloudのホットリロード時に古いboat_aiが残るのを防止
if (
    not hasattr(boat_ai, "load_selection_profile")
    or not hasattr(boat_ai, "score_race_for_selection")
    or not hasattr(boat_ai, "is_race_finished_by_deadline")
):
    boat_ai = importlib.reload(boat_ai)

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
if "scan_selected_place" not in st.session_state:
    st.session_state["scan_selected_place"] = "大村"
if "bt_selected_place" not in st.session_state:
    st.session_state["bt_selected_place"] = "大村"
if "top10_selected_place" not in st.session_state:
    st.session_state["top10_selected_place"] = "大村"
if "race_no" not in st.session_state:
    st.session_state["race_no"] = 1
if "budget_yen" not in st.session_state:
    st.session_state["budget_yen"] = 1000
if "odds_snapshots" not in st.session_state:
    st.session_state["odds_snapshots"] = {}
if "orig_exhibit_store" not in st.session_state:
    st.session_state["orig_exhibit_store"] = {}

place_names = list(boat_ai.PLACES.keys())
code_to_place = {code: name for name, code in boat_ai.PLACES.items()}

# 競艇公式6色
BOAT_STYLE = {
    1: ("#FFFFFF", "#0F172A", "#64748B"),
    2: ("#1E293B", "#FFFFFF", "#0F172A"),
    3: ("#DC2626", "#FFFFFF", "#B91C1C"),
    4: ("#2563EB", "#FFFFFF", "#1D4ED8"),
    5: ("#FACC15", "#0F172A", "#CA8A04"),
    6: ("#16A34A", "#FFFFFF", "#15803D"),
}

# 予想印スタイル
MARK_STYLE = {
    "◎": ("#E11D48", "#FFE4E6"),
    "○": ("#0F766E", "#CCFBF1"),
    "▲": ("#B45309", "#FEF3C7"),
    "△": ("#1D4ED8", "#DBEAFE"),
    "☆": ("#475569", "#F1F5F9"),
    "":  ("#94A3B8", "transparent"),
}

st.markdown(
    """
<style>
:root { color-scheme: light !important; }
#MainMenu, footer, header { visibility: hidden; }
.stDeployButton { display: none; }

/* ============================================================
   BOAT AI — ⑦ Warm Ivory × Obsidian Black & Champagne Gold
   イメージ⑦完全再現 ＋ iPhoneダークモード完全耐性
   ============================================================ */
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stHeader"] {
    background-color: #F7F4EE !important;
    color: #141519 !important;
}

html, body, [class*="css"] {
    font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif;
    font-variant-numeric: tabular-nums;
    color: #141519;
    -webkit-font-smoothing: antialiased;
}
.block-container {
    padding-top: 0.75rem;
    padding-bottom: 3.6rem;
    max-width: 680px;
}

.stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown h1, .stMarkdown h2, .stMarkdown h3,
.stCheckbox label, .stToggle label, .stSelectbox label, .stDateInput label,
.stMultiSelect label, .stTextInput label, .stFileUploader label,
[data-testid="stWidgetLabel"] p {
    color: #141519 !important;
}
[data-testid="stCaptionContainer"] p,
.stCaption {
    color: #7A7265 !important;
    font-size: 11.5px !important;
}

/* 通常エキスパンダー：軽やかな純白×ゴールド細線（黒く重くしない！） */
[data-testid="stExpander"] {
    background-color: #FFFFFF !important;
    border: 1.5px solid #E5DAC2 !important;
    border-radius: 13px !important;
    overflow: hidden !important;
    box-shadow: 0 2px 8px rgba(20, 21, 25, 0.04) !important;
    margin-bottom: 9px !important;
}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] details summary {
    background-color: #FFFFFF !important;
    background-image: none !important;
    color: #141519 !important;
    border-bottom: none !important;
    padding: 10px 14px !important;
    font-weight: 800 !important;
}
[data-testid="stExpander"] summary p,
[data-testid="stExpander"] summary span,
[data-testid="stExpander"] details summary p {
    color: #141519 !important;
    font-weight: 800 !important;
    font-size: 13px !important;
}
[data-testid="stExpander"] summary svg {
    fill: #966D1B !important;
    color: #966D1B !important;
}
[data-testid="stExpanderDetails"] {
    background-color: #FFFFFF !important;
    color: #141519 !important;
    border-top: 1px solid #F0E8D8 !important;
    padding-top: 10px !important;
}

/* ⑦ イメージ完全再現：漆黒×ゴールド見出し＋純白カード（全場ランキング・AI推奨レース用） */
.lux-card {
    background: #FFFFFF;
    border: 1.5px solid #DEC68B;
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 0 6px 20px rgba(20, 21, 25, 0.07);
    margin: 10px 0 13px 0;
}
.lux-card-head {
    background: linear-gradient(135deg, #21232A 0%, #101116 100%);
    padding: 13px 16px;
    border-bottom: 2px solid #C59B43;
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
}
.lux-head-title {
    font-size: 16px; font-weight: 900; color: #F3D58A; letter-spacing: 0.03em; line-height: 1.2;
}
.lux-head-sub {
    font-size: 9.5px; font-weight: 700; color: #B8AE9B; letter-spacing: 0.1em; margin-top: 2px;
}
.lux-head-ico {
    font-size: 22px; line-height: 1; flex-shrink: 0;
}
.lux-card-body {
    padding: 13px 15px 14px 15px;
    background: #FFFFFF;
}
.lux-kpi-grid {
    display: grid; grid-template-columns: 1fr 1fr; gap: 0;
    padding-bottom: 12px; margin-bottom: 10px;
    border-bottom: 1px solid #EFEAE0;
}
.lux-kpi-cell {
    display: flex; align-items: baseline; justify-content: center; gap: 7px;
    padding: 2px 6px;
}
.lux-kpi-cell:first-child { border-right: 1px solid #EFEAE0; }
.lux-kpi-lbl { font-size: 11.5px; font-weight: 800; color: #8A7F6D; }
.lux-kpi-val { font-size: 24px; font-weight: 900; color: #141519; letter-spacing: -0.02em; line-height: 1; }
.lux-kpi-up { font-size: 13px; font-weight: 900; color: #C59B43; }

.lux-rank-row {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 2px;
    border-bottom: 1px solid #F3EEE4;
}
.lux-rank-row:last-child { border-bottom: none; padding-bottom: 2px; }
.lux-rank-left { display: flex; align-items: center; gap: 7px; min-width: 0; }
.lux-rank-ico { font-size: 15px; font-weight: 900; color: #8C651B; min-width: 26px; text-align: center; }
.lux-rank-place { font-size: 14.5px; font-weight: 900; color: #141519; white-space: nowrap; }
.lux-rank-right { width: 54%; flex-shrink: 0; }
.lux-rank-nums {
    display: flex; justify-content: space-between; font-size: 11px; font-weight: 800;
    color: #3D3830; margin-bottom: 4px;
}
.lux-rank-bar-track {
    width: 100%; height: 6px; border-radius: 999px; background: #1E2027; overflow: hidden;
}
.lux-rank-bar-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #E8C97A 0%, #C59B43 100%);
}

/* ⑦ AI推奨レース：2×3 6艇グリッド ＋ 3連単フォーカスカード */
.lux-race-card {
    background: #FFFFFF;
    border: 1.5px solid #DEC68B;
    border-radius: 16px;
    padding: 15px 15px 14px 15px;
    margin: 10px 0 12px 0;
    box-shadow: 0 6px 20px rgba(20, 21, 25, 0.06);
}
.lux-race-top {
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
    margin-bottom: 11px;
}
.lux-race-title { font-size: 17px; font-weight: 900; color: #141519; line-height: 1.2; }
.lux-race-sub { font-size: 11.5px; font-weight: 700; color: #7A7265; margin-top: 3px; }
.lux-conf-pill {
    font-size: 11px; font-weight: 900; padding: 5px 11px; border-radius: 999px;
    background: linear-gradient(135deg, #C8A048 0%, #A97E26 100%);
    color: #FFFFFF; letter-spacing: 0.03em; white-space: nowrap; flex-shrink: 0;
    box-shadow: 0 2px 8px rgba(178, 132, 38, 0.28);
}
.lux-conf-pill-red { background: #DC2626; }
.lux-conf-pill-skip { background: #8A7F6D; }

.lux-6grid {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px 6px;
    padding: 10px 2px 12px 2px;
    border-top: 1px solid #F0E9DC;
    border-bottom: 1px solid #F0E9DC;
    margin-bottom: 12px;
}
.lux-6cell {
    display: flex; align-items: center; gap: 6px; min-width: 0;
}
.lux-6name {
    font-size: 12.5px; font-weight: 800; color: #141519;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.lux-6pct { font-size: 10px; font-weight: 700; color: #8A7F6D; }

.lux-focus-box {
    background: #FAF7F0;
    border: 1px solid #EAE0CB;
    border-radius: 12px;
    padding: 11px 13px;
}
.lux-focus-head {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 8px;
}
.lux-focus-title { font-size: 13px; font-weight: 900; color: #141519; }
.lux-focus-tag {
    font-size: 10.5px; font-weight: 800; padding: 2px 9px; border-radius: 999px;
    background: #C59B43; color: #FFFFFF;
}
.lux-focus-row {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 5px 0;
    border-top: 1px dashed #E5DAC2;
}
.lux-focus-row:first-of-type { border-top: none; }
.lux-focus-odd { font-size: 14px; font-weight: 900; color: #141519; }
.lux-focus-role { font-size: 11.5px; font-weight: 800; color: #8C651B; margin-left: 5px; }

/* コピー用コードブロック */
.stCode pre, [data-testid="stCode"] pre {
    white-space: pre-wrap !important;
    word-break: break-word !important;
    background-color: #FAF8F3 !important;
    color: #141519 !important;
    border: 1.5px solid #E4D8BF !important;
    border-radius: 11px !important;
    font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", sans-serif !important;
    font-size: 13px !important;
    line-height: 1.65 !important;
}
.stCode code, [data-testid="stCode"] code {
    color: #141519 !important;
    white-space: pre-wrap !important;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: #FAF8F3 !important;
    border: 1.5px dashed #C59B43 !important;
    border-radius: 12px !important;
    color: #3D3830 !important;
}
[data-testid="stFileUploaderDropzone"] small,
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] div {
    color: #3D3830 !important;
}
[data-testid="stFileUploaderDropzone"] button {
    background-color: #141519 !important;
    color: #F3D58A !important;
    border: 1.5px solid #C59B43 !important;
    font-weight: 800 !important;
}

/* ブランドヘッダー */
.brand-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 2px 2px 11px 2px;
    border-bottom: 1px solid #E5DAC2;
    margin-bottom: 11px;
}
.brand-left { display: flex; align-items: center; gap: 10px; }
.brand-emblem {
    width: 35px; height: 35px; border-radius: 10px;
    background: linear-gradient(135deg, #22252D 0%, #101116 100%);
    border: 1.5px solid #C59B43;
    color: #F3D58A; font-weight: 900; font-size: 14px;
    display: inline-flex; align-items: center; justify-content: center;
    box-shadow: 0 3px 9px rgba(20, 21, 25, 0.14);
    flex-shrink: 0;
}
.brand-title {
    font-size: 21px; font-weight: 900; letter-spacing: 0.08em; color: #141519;
    line-height: 1.08;
}
.brand-accent { color: #B28426; }
.brand-sub {
    font-size: 8.5px; font-weight: 800; letter-spacing: 0.13em; color: #8A7F6D;
    margin-top: 2px;
}
.brand-tag {
    font-size: 11px; font-weight: 800; padding: 5px 12px; border-radius: 999px;
    background: linear-gradient(135deg, #1F2128 0%, #101116 100%);
    color: #F3D58A;
    border: 1.5px solid #C59B43;
    box-shadow: 0 3px 10px rgba(20, 21, 25, 0.14);
    letter-spacing: 0.03em;
    white-space: nowrap;
}

/* 全ボタン */
.stButton button,
.stDownloadButton button,
[data-testid="stPopover"] button,
button[data-testid="stBaseButton-secondary"] {
    border-radius: 12px !important;
    font-weight: 800 !important;
    font-size: 13.5px !important;
    min-height: 42px !important;
    background-color: #FFFFFF !important;
    background-image: none !important;
    color: #141519 !important;
    border: 1.5px solid #E3D7BF !important;
    box-shadow: 0 2px 6px rgba(20, 21, 25, 0.04) !important;
    transition: all 0.15s ease !important;
}
.stButton button p,
.stButton button span,
.stDownloadButton button p,
[data-testid="stPopover"] button p,
button[data-testid="stBaseButton-secondary"] p {
    color: #141519 !important;
}
.stButton button:hover,
.stDownloadButton button:hover,
[data-testid="stPopover"] button:hover {
    background-color: #FBF6EA !important;
    border-color: #C59B43 !important;
    color: #141519 !important;
}
.stButton button[kind="primary"],
button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #22252D 0%, #101116 100%) !important;
    color: #F3D58A !important;
    font-weight: 900 !important;
    border: 1.5px solid #C59B43 !important;
    box-shadow: 0 4px 14px rgba(20, 21, 25, 0.18) !important;
}
.stButton button[kind="primary"] p,
.stButton button[kind="primary"] span,
button[data-testid="stBaseButton-primary"] p {
    color: #F3D58A !important;
}
.stButton button:disabled {
    background-color: #ECE7DC !important;
    color: #9C9486 !important;
    border-color: #DDD5C4 !important;
}
.stButton button:disabled p {
    color: #9C9486 !important;
}

/* ピル（未選択＝白＋ゴールド枠、選択中＝漆黒＋ゴールド文字を確実に分離） */
[data-testid="stButtonGroup"] button:not([aria-pressed="true"]):not([aria-selected="true"]):not([aria-checked="true"]):not([kind="pillsActive"]):not([data-testid*="Active"]),
button[kind="pills"],
button[data-testid="stBaseButton-pills"] {
    background-color: #FFFFFF !important;
    background-image: none !important;
    color: #141519 !important;
    border: 1.5px solid #E3D7BF !important;
    font-weight: 800 !important;
    font-size: 12.5px !important;
    border-radius: 999px !important;
    padding: 4px 11px !important;
    box-shadow: 0 1px 3px rgba(20, 21, 25, 0.04) !important;
}
[data-testid="stButtonGroup"] button:not([aria-pressed="true"]):not([aria-selected="true"]):not([aria-checked="true"]):not([kind="pillsActive"]):not([data-testid*="Active"]) p,
[data-testid="stButtonGroup"] button:not([aria-pressed="true"]):not([aria-selected="true"]):not([aria-checked="true"]):not([kind="pillsActive"]):not([data-testid*="Active"]) span,
button[kind="pills"] p,
button[kind="pills"] span,
button[data-testid="stBaseButton-pills"] p,
button[data-testid="stBaseButton-pills"] span {
    color: #141519 !important;
}
[data-testid="stButtonGroup"] button[aria-pressed="true"],
[data-testid="stButtonGroup"] button[aria-selected="true"],
[data-testid="stButtonGroup"] button[aria-checked="true"],
[data-testid="stButtonGroup"] button[kind="pillsActive"],
[data-testid="stButtonGroup"] button[data-testid*="Active"],
button[kind="pillsActive"],
button[data-testid="stBaseButton-pillsActive"] {
    background: linear-gradient(135deg, #22252D 0%, #101116 100%) !important;
    background-color: #141519 !important;
    color: #F3D58A !important;
    border: 1.5px solid #C59B43 !important;
    font-weight: 900 !important;
    font-size: 12.5px !important;
    border-radius: 999px !important;
    padding: 4px 11px !important;
    box-shadow: 0 3px 10px rgba(20, 21, 25, 0.16) !important;
}
[data-testid="stButtonGroup"] button[aria-pressed="true"] p,
[data-testid="stButtonGroup"] button[aria-pressed="true"] span,
[data-testid="stButtonGroup"] button[aria-selected="true"] p,
[data-testid="stButtonGroup"] button[aria-selected="true"] span,
[data-testid="stButtonGroup"] button[aria-checked="true"] p,
[data-testid="stButtonGroup"] button[aria-checked="true"] span,
[data-testid="stButtonGroup"] button[kind="pillsActive"] p,
[data-testid="stButtonGroup"] button[kind="pillsActive"] span,
[data-testid="stButtonGroup"] button[data-testid*="Active"] p,
[data-testid="stButtonGroup"] button[data-testid*="Active"] span,
button[kind="pillsActive"] p,
button[kind="pillsActive"] span,
button[data-testid="stBaseButton-pillsActive"] p,
button[data-testid="stBaseButton-pillsActive"] span {
    color: #F3D58A !important;
}

.stLinkButton > a {
    border-radius: 12px !important; font-weight: 800 !important;
    background: #FFFFFF !important; border: 1.5px solid #141519 !important;
    color: #141519 !important; box-shadow: 0 2px 6px rgba(20, 21, 25, 0.06);
}
.stLinkButton > a p, .stLinkButton > a span {
    color: #141519 !important;
}

/* セレクトボックス＆入力欄（iPhoneダークモードでの黒潰れを完全封殺！） */
[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"] {
    background-color: #FFFFFF !important;
    background-image: none !important;
    border: 1.5px solid #DDD1B8 !important;
    color: #141519 !important;
    border-radius: 11px !important;
}
[data-testid="stSelectbox"] div[data-baseweb="select"] *,
div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-baseweb="input"] input {
    color: #141519 !important;
    -webkit-text-fill-color: #141519 !important;
}
div[data-baseweb="select"] svg {
    fill: #8C651B !important;
    color: #8C651B !important;
}

.panel-label {
    font-size: 12px; font-weight: 900; color: #8C651B; margin: 12px 0 6px 2px;
    display: flex; align-items: center; justify-content: space-between;
}
.panel-sub { font-size: 11px; color: #857D70; font-weight: 700; }
.sec-label {
    font-size: 13px; font-weight: 900; color: #141519; margin: 15px 0 8px 2px;
    display: flex; align-items: center; justify-content: space-between;
}
.sec-sub { font-size: 11px; color: #857D70; font-weight: 700; }

.stTabs [data-baseweb="tab-list"] {
    gap: 6px; background: #EAE3D5 !important; padding: 5px; border-radius: 13px;
    border: 1px solid #DDD2BC;
}
.stTabs [data-baseweb="tab"] {
    flex: 1; border-radius: 9px; padding: 9px 6px;
    font-size: 13px; font-weight: 800;
    background: transparent !important;
    color: #5C564D !important;
    justify-content: center;
}
.stTabs [data-baseweb="tab"] p,
.stTabs [data-baseweb="tab"] span,
.stTabs [data-baseweb="tab"] div {
    color: #5C564D !important;
    font-weight: 800 !important;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #22252D 0%, #101116 100%) !important;
    color: #F3D58A !important;
    border: 1px solid #C59B43 !important;
    box-shadow: 0 2px 8px rgba(20, 21, 25, 0.16);
}
.stTabs [aria-selected="true"] p,
.stTabs [aria-selected="true"] span,
.stTabs [aria-selected="true"] div {
    color: #F3D58A !important;
    font-weight: 900 !important;
}
.stTabs [data-baseweb="tab-highlight"] { display: none; }

.race-hero {
    background: #FFFFFF;
    border: 1.5px solid #DEC68B;
    border-top: 4px solid #141519;
    border-radius: 15px; padding: 14px 16px; margin: 11px 0 10px 0;
    box-shadow: 0 5px 16px rgba(20, 21, 25, 0.05);
}
.race-hero-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.race-hero-name { font-size: 20px; font-weight: 900; color: #141519; }
.race-hero-date { font-size: 11.5px; color: #857D70; font-weight: 700; }
.race-hero-sub { font-size: 12px; color: #5C564D; margin-top: 3px; font-weight: 600; }
.chip-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.info-chip {
    font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 7px;
    background: #F7F4EE; color: #3D3830; border: 1px solid #E3D7BF;
}
.info-chip-ok { background: #ECFDF5; color: #047857; border-color: #6EE7B7; }
.info-chip-warn { background: #FFFBEB; color: #B45309; border-color: #FCD34D; }
.info-chip-boost { background: #FBF6EA; color: #8C651B; border-color: #DEC68B; }

.orig-card {
    background: #FFFFFF; border: 1.5px solid #C59B43; border-radius: 15px;
    padding: 13px 14px; margin: 10px 0 12px 0;
    box-shadow: 0 4px 14px rgba(197, 155, 67, 0.11);
}
.orig-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 9px; }
.orig-title { font-size: 14px; font-weight: 900; color: #141519; }
.orig-done {
    font-size: 11px; font-weight: 800; padding: 3px 9px; border-radius: 999px;
    background: #141519; color: #F3D58A; border: 1px solid #C59B43;
}
.orig-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.orig-table th {
    color: #5C564D; font-weight: 800; text-align: center;
    padding: 6px 3px; border-bottom: 2px solid #E4D8BF; font-size: 11px; background: #FAF8F3;
}
.orig-table th:first-child { text-align: left; padding-left: 6px; }
.orig-table td {
    padding: 7px 3px; text-align: center; color: #141519;
    border-bottom: 1px solid #EFEAE0; font-weight: 700;
}
.orig-table td:first-child { text-align: left; padding-left: 4px; }
.orig-best { color: #8C651B !important; background: #FBF6EA; font-weight: 900 !important; border-radius: 4px; }
.orig-eval-pill {
    display: inline-block; font-size: 10.5px; font-weight: 800;
    padding: 2px 6px; border-radius: 5px; background: #141519; color: #F3D58A; white-space: nowrap;
}
.orig-eval-plain { color: #857D70; font-size: 11px; font-weight: 600; }

.danger-banner { border-radius: 14px; padding: 11px 14px; margin-bottom: 10px; }
.danger-red { background: #FEF2F2; border: 1.5px solid #DC2626; }
.danger-yellow { background: #FFFBEB; border: 1.5px solid #D97706; }
.danger-green { background: #F0FDF4; border: 1.5px solid #16A34A; }
.danger-title { font-size: 13.5px; font-weight: 900; margin-bottom: 3px; }
.danger-red .danger-title { color: #B91C1C; }
.danger-yellow .danger-title { color: #92400E; }
.danger-green .danger-title { color: #166534; }
.danger-desc { font-size: 12px; color: #1F242D; line-height: 1.5; font-weight: 600; }
.danger-reasons { font-size: 11.5px; color: #5C564D; margin-top: 4px; line-height: 1.55; }

.radar-box {
    background: #FFF7ED; border: 1.5px solid #EA580C;
    border-radius: 14px; padding: 12px 15px; margin: 10px 0 12px 0;
}
.radar-title { font-size: 13.5px; font-weight: 900; color: #C2410C; margin-bottom: 6px; }
.radar-item {
    display: flex; align-items: center; justify-content: space-between;
    font-size: 12.5px; padding: 6px 0; color: #141519; border-top: 1px solid #FED7AA;
}
.radar-item:first-of-type { border-top: none; }
.drop-badge {
    display: inline-block; font-size: 10.5px; font-weight: 900;
    padding: 2px 7px; border-radius: 5px; margin-left: 5px;
    background: #FFEDD5; color: #C2410C; border: 1px solid #FDBA74;
}
.rise-badge {
    display: inline-block; font-size: 10.5px; font-weight: 900;
    padding: 2px 7px; border-radius: 5px; margin-left: 5px;
    background: #FBF6EA; color: #8C651B; border: 1px solid #DEC68B;
}

.wt-verdict {
    background: #FFFFFF; border: 1.5px solid #C59B43;
    border-radius: 15px; padding: 15px 16px; margin-bottom: 11px;
    box-shadow: 0 6px 18px rgba(197, 155, 67, 0.13);
}
.wt-verdict-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 11px; }
.conf-badge {
    display: inline-flex; align-items: center; gap: 5px;
    font-size: 12px; font-weight: 900; padding: 4px 11px; border-radius: 8px;
}
.conf-s { background: linear-gradient(135deg, #22252D 0%, #101116 100%); color: #F3D58A; border: 1.5px solid #C59B43; }
.conf-a { background: #B28426; color: #FFFFFF; }
.conf-b { background: #3D3830; color: #FFFFFF; }
.conf-skip { background: #ECE7DC; color: #5C564D; }
.conf-red { background: #DC2626; color: #FFFFFF; }
.conf-reason { font-size: 12px; color: #5C564D; font-weight: 700; text-align: right; }
.wt-grid-row {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 8px 0; border-top: 1px solid #EFEAE0;
}
.wt-lbl { font-size: 12px; font-weight: 800; color: #857D70; }
.wt-val { font-size: 14px; font-weight: 800; color: #141519; text-align: right; }

.boat-badge {
    display: inline-flex; align-items: center; justify-content: center;
    width: 30px; height: 30px; border-radius: 8px; font-weight: 900; font-size: 15px; line-height: 1; flex-shrink: 0;
    box-shadow: 0 1px 3px rgba(20, 21, 25, 0.16);
}
.boat-badge-sm {
    display: inline-flex; align-items: center; justify-content: center;
    width: 22px; height: 22px; border-radius: 6px; font-weight: 900; font-size: 12px; line-height: 1; flex-shrink: 0;
    box-shadow: 0 1px 2px rgba(20, 21, 25, 0.12);
}
.mark-pill {
    display: inline-flex; align-items: center; justify-content: center;
    width: 28px; height: 28px; border-radius: 999px; font-size: 16px; font-weight: 900; flex-shrink: 0;
}

.wt-racer {
    background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 14px;
    padding: 11px 13px; margin-bottom: 8px;
    box-shadow: 0 2px 8px rgba(20, 21, 25, 0.04);
}
.wt-racer-honmei {
    border-color: #C59B43;
    background: linear-gradient(135deg, #FBF6EA 0%, #FFFFFF 65%);
    box-shadow: 0 4px 12px rgba(197, 155, 67, 0.12);
}
.wt-racer-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.wt-racer-left { display: flex; align-items: center; gap: 8px; min-width: 0; }
.racer-name { font-size: 15px; font-weight: 900; color: #141519; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.class-tag {
    font-size: 10px; font-weight: 800; padding: 2px 6px; border-radius: 5px;
    background: #F7F4EE; color: #5C564D; border: 1px solid #E3D7BF; margin-left: 5px; vertical-align: middle;
}
.class-a1 { background: #141519; color: #F3D58A; border-color: #C59B43; }
.wt-kg { font-size: 10.5px; color: #857D70; font-weight: 700; margin-left: 5px; }
.boost-dot { font-size: 10.5px; font-weight: 800; color: #B28426; margin-left: 4px; }
.prob-val { font-size: 18px; font-weight: 900; color: #141519; line-height: 1.05; }
.score-sub { font-size: 11px; color: #857D70; font-weight: 700; }

.bar-track { width: 100%; height: 6px; border-radius: 999px; background: #EFEAE0; margin: 8px 0 7px 0; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #DFBE6F 0%, #B88A2E 68%, #141519 100%); }
.metrics-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px;
    font-size: 11.5px; color: #6E675C; font-weight: 600;
    background: #FAF8F3; border-radius: 8px; padding: 6px 8px;
    border: 1px solid #F0EAE0;
}
.metrics-grid b { color: #141519; font-weight: 900; }

.alloc-summary {
    background: #FAF8F3; border: 1.5px solid #DEC68B; border-radius: 14px;
    padding: 13px 12px; margin: 8px 0 11px 0;
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; text-align: center;
    box-shadow: 0 3px 10px rgba(197, 155, 67, 0.09);
}
.alloc-k { font-size: 11px; color: #7C756A; font-weight: 800; }
.alloc-v { font-size: 18px; color: #141519; font-weight: 900; margin-top: 3px; }
.alloc-v-pos { color: #966D1B; }

.bet-card {
    background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 14px;
    padding: 12px 14px; margin-bottom: 8px; box-shadow: 0 2px 7px rgba(20, 21, 25, 0.04);
}
.bet-card-ev {
    background: linear-gradient(135deg, #FBF6EA 0%, #FFFFFF 75%);
    border: 1.5px solid #C59B43;
    box-shadow: 0 4px 12px rgba(197, 155, 67, 0.12);
}
.bet-card-trap { background: linear-gradient(135deg, #FEF2F2 0%, #FFFFFF 75%); border: 1.5px solid #F87171; }
.bet-row-main { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.bet-row-alloc {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    margin-top: 9px; padding-top: 8px; border-top: 1px dashed #E3D7BF; font-size: 12.5px;
}
.stake-pill {
    background: linear-gradient(135deg, #22252D 0%, #101116 100%);
    color: #F3D58A; border: 1px solid #C59B43;
    font-weight: 900; padding: 3px 11px; border-radius: 7px; font-size: 13px;
}
.payout-ok { color: #047857; font-weight: 900; }
.payout-ng { color: #DC2626; font-weight: 900; }
.bet-odds { font-size: 17px; font-weight: 900; color: #141519; }
.bet-prob { font-size: 11.5px; color: #5C564D; margin-top: 2px; font-weight: 600; }
.ev-badge { display: inline-block; font-size: 11px; font-weight: 900; padding: 2px 7px; border-radius: 6px; margin-left: 5px; }
.ev-high { background: #141519; color: #F3D58A; border: 1px solid #C59B43; }
.ev-mid { background: #EDE7DA; color: #5C564D; }
.ev-trap { background: #FEE2E2; color: #B91C1C; border: 1px solid #FCA5A5; }
.dist-tag {
    display: inline-block; font-size: 10.5px; font-weight: 800; padding: 2px 7px;
    border-radius: 5px; margin-top: 4px; background: #FBF6EA; color: #8C651B; border: 1px solid #DEC68B;
}

.scan-card {
    background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 14px;
    padding: 13px 15px; margin-bottom: 7px; box-shadow: 0 2px 7px rgba(20, 21, 25, 0.04);
}
.scan-card-hot {
    background: linear-gradient(135deg, #FBF6EA 0%, #FFFFFF 75%);
    border: 1.5px solid #C59B43;
    box-shadow: 0 4px 12px rgba(197, 155, 67, 0.12);
}
.scan-card-red { opacity: 0.78; background: #FEF2F2; border-color: #FCA5A5; }
.scan-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 7px; }
.scan-meta { font-size: 12.5px; color: #3D3830; line-height: 1.65; font-weight: 600; }

.pack-banner {
    background: linear-gradient(135deg, #1F2128 0%, #101116 100%);
    border: 1.5px solid #C59B43; border-radius: 15px;
    padding: 14px 16px; margin: 11px 0 9px 0;
    box-shadow: 0 5px 16px rgba(20, 21, 25, 0.16);
}
.pack-banner-title { font-size: 14.5px; font-weight: 900; color: #F3D58A; margin-bottom: 4px; }
.pack-banner-sub { font-size: 12px; color: #E4D8BF; font-weight: 600; line-height: 1.55; }

.kanpe-box {
    background: #FBF6EA; border: 1.5px solid #DEC68B; border-radius: 12px;
    padding: 11px 14px; margin: 8px 0 11px 0; font-size: 13.5px; color: #141519; line-height: 1.7;
}
.bt-summary-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin: 12px 0 14px 0; }
.bt-sum-card {
    background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 15px;
    padding: 14px 14px; box-shadow: 0 3px 10px rgba(20, 21, 25, 0.04);
}
.bt-sum-card-ev {
    border: 1.5px solid #C59B43;
    background: linear-gradient(135deg, #FBF6EA 0%, #FFFFFF 65%);
}
.bt-sum-title { font-size: 12px; font-weight: 800; color: #5C564D; margin-bottom: 5px; }
.bt-sum-roi { font-size: 26px; font-weight: 900; line-height: 1.1; }
.bt-pos { color: #059669; }
.bt-neg { color: #DC2626; }
.bt-flat { color: #141519; }
.bt-sum-meta { font-size: 12px; color: #3D3830; margin-top: 7px; line-height: 1.65; font-weight: 600; }

.bt-race-card { background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 14px; padding: 12px 14px; margin-bottom: 8px; }
.bt-race-card-hit { border: 1.5px solid #C59B43; background: linear-gradient(135deg, #FBF6EA 0%, #FFFFFF 65%); }
.bt-race-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 7px; }
.bt-race-no { font-size: 15.5px; font-weight: 900; color: #141519; min-width: 34px; }
.bt-payout { font-size: 14.5px; font-weight: 900; color: #966D1B; }
.bt-strat-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; font-size: 12px; padding-top: 7px; border-top: 1px solid #EFEAE0; margin-top: 7px; }
.bt-pill { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 6px; white-space: nowrap; }
.bt-pill-hit { background: #141519; color: #F3D58A; border: 1px solid #C59B43; }
.bt-pill-miss { background: #F7F4EE; color: #7C756A; }
.bt-pill-skip { background: #EDE7DA; color: #5C564D; }
.bt-combos { font-size: 12px; color: #3D3830; margin-top: 3px; word-break: break-word; font-weight: 600; }
.bt-hit-comb { color: #8C651B; font-weight: 900; text-decoration: underline; }

.learn-box { background: #FBF6EA; border: 1.5px solid #C59B43; border-radius: 14px; padding: 13px 15px; margin: 12px 0 10px 0; }
.learn-title { font-size: 14px; font-weight: 900; color: #141519; margin-bottom: 5px; }
.learn-text { font-size: 12.5px; color: #3D3830; line-height: 1.65; font-weight: 600; }
.note-box {
    background: #FFFFFF; border: 1px solid #EAE2D2; border-left: 4px solid #C59B43;
    border-radius: 0 12px 12px 0; padding: 11px 14px; margin-bottom: 12px;
    font-size: 12.5px; color: #141519; line-height: 1.65; font-weight: 600;
}
.guide-card {
    background: #FFFFFF; border: 1.5px solid #EAE2D2; border-radius: 15px;
    padding: 16px 18px; margin-top: 14px; box-shadow: 0 3px 10px rgba(20, 21, 25, 0.04);
}
.guide-title { font-size: 14.5px; font-weight: 900; color: #141519; margin-bottom: 8px; }
.guide-step { font-size: 13px; color: #3D3830; line-height: 1.8; font-weight: 600; }
.guide-step b { color: #966D1B; }
.empty-box {
    background: #FFFFFF; border: 1.5px dashed #D8C9A8; border-radius: 13px;
    padding: 17px; text-align: center; font-size: 12.5px; color: #5C564D; line-height: 1.65; font-weight: 600;
}
</style>
""",
    unsafe_allow_html=True,
)


# ============================================================
# コア便利関数
# ============================================================
@st.cache_data(ttl=300, show_spinner=False)
def fetch_active_places_info(date_str: str) -> dict:
    if hasattr(boat_ai, "fetch_active_places_safe"):
        info = boat_ai.fetch_active_places_safe(date_str)
        if info.get("active") or info.get("canceled"):
            return info
    cache = boat_ai.load_daily_cache_file()
    if cache.get("date") == date_str and cache.get("active_places"):
        return {"active": list(cache["active_places"]), "canceled": []}
    return {"active": [], "canceled": []}


def fetch_active_places(date_str: str) -> list:
    return fetch_active_places_info(date_str).get("active", [])


@st.cache_data(ttl=21600, show_spinner=False)
def cached_parse_racelist(date_str: str, jcd: str, race: int) -> dict:
    return boat_ai.parse_racelist(date_str, jcd, race, use_daily_cache=True, retries=2, timeout=(8, 20))


@st.cache_data(ttl=300, show_spinner=False)
def cached_parse_beforeinfo(date_str: str, jcd: str, race: int, bust: int = 0) -> dict:
    return boat_ai.parse_beforeinfo(date_str, jcd, race, retries=2, timeout=(8, 20))


@st.cache_data(ttl=300, show_spinner=False)
def cached_fetch_trifecta_odds(date_str: str, jcd: str, race: int, bust: int = 0) -> dict:
    return boat_ai.fetch_trifecta_odds(date_str, jcd, race, retries=2, timeout=(8, 20))


@st.cache_resource
def _raw_shared_cache() -> dict:
    """スマホのスリープやタブ切替でも消えないサーバー側メモリキャッシュ"""
    return {}


def get_shared_cache() -> dict:
    """バージョン更新時のホットリロードでもKeyErrorを起こさない安全なキャッシュ取得"""
    cache = _raw_shared_cache()
    for k in ("predict", "scan", "top10_all", "top10_venue", "backtest", "bt_race", "note_pack"):
        cache.setdefault(k, {})
    cache.setdefault("bust_counter", 0)
    return cache


def _prune_cache(d: dict, max_items: int):
    while len(d) > max_items:
        oldest_key = next(iter(d))
        d.pop(oldest_key, None)


def _save_predict_cache(race_key: str, res_obj: dict):
    sc = get_shared_cache()["predict"]
    sc[race_key] = res_obj
    _prune_cache(sc, 160)


def _get_predict_cache(race_key: str):
    return get_shared_cache()["predict"].get(race_key)


def _register_scan_items_to_predict_cache(items: list):
    """お宝スキャンで取得した全レースを予想キャッシュにも自動登録（既存のAI推理・オリジナル展示は維持）"""
    sc = get_shared_cache()["predict"]
    for it in items:
        r_key = f"{it['date_str']}_{it['place']}_{it['race']}"
        prev = sc.get(r_key, {})
        sc[r_key] = {
            "place": it["place"], "race": it["race"], "date_str": it["date_str"],
            "data": it["data"], "ranked": it["ranked"], "notes": it["notes"],
            "top_prob": it["top_prob"], "ev_list": it["ev_list"],
            "distortion": it["distortion"], "danger": it["danger"],
            "odds_move": it["odds_move"], "odds_map": it["odds_map"],
            "sel": it.get("sel") or prev.get("sel"),
            "from_selection": prev.get("from_selection", False),
            "orig_exhibit": prev.get("orig_exhibit") or it.get("orig_exhibit", {}),
            "boaters": prev.get("boaters", []),
            "use_ai": prev.get("use_ai", False),
            "ai_report": prev.get("ai_report", ""),
            "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
        }
    _prune_cache(sc, 160)


def pick_chips(label: str, options: list, current_val, key: str, fmt_fn=None):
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
    idx = options.index(current_val) if current_val in options else 0
    return st.selectbox(
        label,
        options=options,
        index=idx,
        format_func=fmt_fn if fmt_fn else (lambda x: str(x)),
        key=f"fb_{key}",
        label_visibility="collapsed",
    )


def render_place_selector(date_obj: datetime.date, state_key: str, prefix: str, title: str) -> str:
    date_str = date_obj.strftime("%Y%m%d")
    place_info = fetch_active_places_info(date_str)
    live_places = place_info.get("active", [])
    canceled_places = place_info.get("canceled", [])

    if canceled_places:
        st.caption(f"🛡️ 本日中止・順延（自動除外済）：{'・'.join(canceled_places)}")

    if live_places:
        st.markdown(
            f'<div class="panel-label"><span>{title}（{len(live_places)}場開催）</span>'
            f'<span class="panel-sub">{date_obj.strftime("%m/%d")} 開催中のみ表示</span></div>',
            unsafe_allow_html=True,
        )
        if st.session_state[state_key] not in live_places:
            st.session_state[state_key] = live_places[0]
        picked = pick_chips(
            title, live_places, st.session_state[state_key],
            key=f"chips_{prefix}_{date_str}",
        )
        if picked != st.session_state[state_key]:
            st.session_state["selected_place"] = picked
            st.session_state["scan_selected_place"] = picked
            st.session_state["bt_selected_place"] = picked
            st.session_state["top10_selected_place"] = picked
            for p_other in ("pred", "scan", "bt", "top10"):
                if p_other != prefix:
                    st.session_state.pop(f"chips_{p_other}_{date_str}", None)
        else:
            st.session_state[state_key] = picked
        return picked

    st.markdown(
        f'<div class="panel-label"><span>{title}（開催一覧取得なし・全24場から選択）</span>'
        f'<span class="panel-sub">{date_obj.strftime("%m/%d")}</span></div>',
        unsafe_allow_html=True,
    )
    idx = place_names.index(st.session_state[state_key]) if st.session_state[state_key] in place_names else 0
    picked = st.selectbox(
        title, place_names, index=idx,
        format_func=lambda p: f"{boat_ai.PLACES[p]} {p}",
        key=f"fallback_all_{prefix}_{date_str}",
        label_visibility="collapsed",
    )
    st.session_state[state_key] = picked
    return picked


def evaluate_danger_sensor(data: dict, ranked: list, ev_list: list, odds_map: dict) -> dict:
    boats = data.get("boats", [])
    wm = boat_ai.extract_weather_metrics(data.get("weather", {}))
    wind_speed = wm["wind_speed"]
    wave_height = wm["wave_height"]

    points = 0
    reasons = []

    if wind_speed >= 6.0:
        points += 3
        reasons.append(f"強風（風速 {wind_speed:.0f}m）で展開が荒れやすい")
    elif wind_speed >= 5.0:
        points += 1
        reasons.append(f"やや強風（風速 {wind_speed:.0f}m）")

    if wave_height >= 6.0:
        points += 3
        reasons.append(f"高波（波高 {wave_height:.0f}cm）の難水面")

    a1_cnt = sum(1 for b in boats if b.get("class") == "A1")
    b_cnt = sum(1 for b in boats if b.get("class") in ("B1", "B2"))
    if a1_cnt == 0 and b_cnt >= 5:
        points += 2
        reasons.append("A1不在のB級戦（実力差が少なく運ゲーになりやすい）")

    f_boats = [b["boat"] for b in boats if "F1" in str(b.get("F", "")) or "F2" in str(b.get("F", ""))]
    f2_in = any("F2" in str(b.get("F", "")) and (b.get("st_course") or b["boat"]) == 1 for b in boats)
    if f2_in:
        points += 3
        reasons.append("イン艇がF2持ち（スタート遅れの大波乱リスク）")
    elif len(f_boats) >= 3:
        points += 2
        reasons.append(f"F持ちが{len(f_boats)}艇もおりスタートが不安定")

    if len(ranked) >= 2:
        p1 = ranked[0]["win_prob"]
        p2 = ranked[1]["win_prob"]
        if p1 < 0.28 and (p1 - p2) < 0.05:
            points += 2
            reasons.append("1着候補が完全に横並びの大混戦")

    if odds_map and not ev_list:
        points += 2
        reasons.append("期待値1.1超えのお宝買い目がゼロ")

    if points >= 5:
        return {
            "level": "RED", "cls": "danger-red", "icon": "🛑 赤信号",
            "title": "🛑 絶対見送りセンサー発動（ここは触らないで！）",
            "desc": "荒れ・運ゲー要素が重なっています。無理に買わず次のレースへ行くのが一番お金が残ります。",
            "reasons": reasons, "points": points,
        }
    if points >= 3:
        return {
            "level": "YELLOW", "cls": "danger-yellow", "icon": "⚠️ 黄信号",
            "title": "⚠️ 荒れ注意報（小額 or 慎重に）",
            "desc": "波乱リスクがやや高めです。買うなら予算を控えめにして、お宝目だけを狙うのが安全です。",
            "reasons": reasons, "points": points,
        }
    return {
        "level": "GREEN", "cls": "danger-green", "icon": "✅ 青信号",
        "title": "✅ 勝負OKコンディション（青信号）",
        "desc": "大きな運ゲー要因はありません。AIの期待値どおりに勝負しやすいレースです。",
        "reasons": reasons, "points": points,
    }


def analyze_odds_movement(race_key: str, current_odds: dict) -> dict:
    now_hm = datetime.datetime.now(JST).strftime("%H:%M")
    snaps = st.session_state["odds_snapshots"]

    if not current_odds:
        return {"has_prev": False, "prev_time": "", "curr_time": now_hm, "drops": [], "rises": [], "diff_map": {}}

    if race_key not in snaps:
        snaps[race_key] = {"time": now_hm, "odds": dict(current_odds)}
        return {"has_prev": False, "prev_time": now_hm, "curr_time": now_hm, "drops": [], "rises": [], "diff_map": {}}

    prev_snap = snaps[race_key]
    prev_odds = prev_snap.get("odds", {})
    prev_time = prev_snap.get("time", "")

    drops = []
    rises = []
    diff_map = {}

    for comb, new_o in current_odds.items():
        old_o = prev_odds.get(comb)
        if not old_o or old_o <= 0 or not new_o or new_o <= 0:
            continue
        pct = (new_o - old_o) / old_o * 100.0
        delta = new_o - old_o
        tag = ""
        if pct <= -12.0 and (old_o - new_o) >= 0.5:
            tag = "drop"
            drops.append({"comb": comb, "old": old_o, "new": new_o, "pct": pct})
        elif pct >= 20.0 and (new_o - old_o) >= 1.0:
            tag = "rise"
            rises.append({"comb": comb, "old": old_o, "new": new_o, "pct": pct})
        diff_map[comb] = {"old": old_o, "new": new_o, "pct": pct, "delta": delta, "tag": tag}

    drops.sort(key=lambda x: x["pct"])
    rises.sort(key=lambda x: x["pct"], reverse=True)

    return {
        "has_prev": True, "prev_time": prev_time, "curr_time": now_hm,
        "drops": drops[:5], "rises": rises[:3], "diff_map": diff_map,
    }


def compute_confidence(ranked: list, ev_list: list, odds_map: dict, danger: dict = None) -> dict:
    if danger and danger.get("level") == "RED":
        return {"grade": "見送り（赤）", "cls": "conf-red", "reason": "絶対見送りセンサー発動・ケン推奨"}
    if not odds_map:
        return {"grade": "暫定", "cls": "conf-skip", "reason": "オッズ未発売のため印＆展開のみ"}
    if not ev_list:
        return {"grade": "見送り", "cls": "conf-skip", "reason": "お宝買い目なし・無理に買わずケン推奨"}
    max_ev = max(x[3] for x in ev_list)
    top1_prob = ranked[0]["win_prob"] if ranked else 0.0
    if max_ev >= 1.50 or (len(ev_list) >= 2 and max_ev >= 1.30):
        return {"grade": "自信度 S", "cls": "conf-s", "reason": f"大チャンス！最大期待値 {max_ev:.2f} のお宝あり"}
    if max_ev >= 1.22 or (top1_prob >= 0.50 and max_ev >= 1.15):
        return {"grade": "自信度 A", "cls": "conf-a", "reason": f"狙い目！割安＆期待値 {max_ev:.2f} を確認"}
    return {"grade": "自信度 B", "cls": "conf-b", "reason": f"小額勝負向け（最大期待値 {max_ev:.2f}）"}


def allocate_budget(items: list, budget: int, mode: str = "even_return") -> dict:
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
        for _ in range(rem_units):
            min_idx = min(
                range(n),
                key=lambda i: (stakes[i] * selected[i]["odd"], -selected[i].get("prob", 0.0)),
            )
            stakes[min_idx] += 100
    else:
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
        "rows": out_rows, "total_cost": total_cost,
        "min_payout": min(payouts) if payouts else 0,
        "max_payout": max(payouts) if payouts else 0,
        "torigami": torigami, "trimmed": trimmed,
    }


def format_formation_lines(combos: list) -> list:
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


def recompute_result_with_orig(res_obj: dict, orig_data: dict, weights: dict):
    ranked, trifecta_probs, notes = boat_ai.score_boats(
        res_obj["data"], res_obj.get("boaters", []), weights=weights, orig_exhibit=orig_data
    )
    distortion = boat_ai.analyze_market_distortion(trifecta_probs, res_obj["odds_map"])
    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    ev_list = distortion["ev_picks"]
    danger = evaluate_danger_sensor(res_obj["data"], ranked, ev_list, res_obj["odds_map"])

    res_obj["ranked"] = ranked
    res_obj["notes"] = notes
    res_obj["top_prob"] = top_prob
    res_obj["ev_list"] = ev_list
    res_obj["distortion"] = distortion
    res_obj["danger"] = danger
    res_obj["orig_exhibit"] = orig_data


def _scan_one_race_worker(scan_date_str: str, jcd: str, scan_place: str, rno: int, weights: dict, orig_data: dict, base_data: dict, bust: int = 0):
    data = copy.deepcopy(base_data)
    data["place"] = scan_place
    try:
        before = cached_parse_beforeinfo(scan_date_str, jcd, rno, bust=bust)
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

    odds_map = cached_fetch_trifecta_odds(scan_date_str, jcd, rno, bust=bust)
    ranked, trifecta_probs, notes = boat_ai.score_boats(
        data, [], weights=weights, orig_exhibit=orig_data
    )
    distortion = boat_ai.analyze_market_distortion(trifecta_probs, odds_map)
    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    ev_list = distortion["ev_picks"]
    danger = evaluate_danger_sensor(data, ranked, ev_list, odds_map)
    conf = compute_confidence(ranked, ev_list, odds_map, danger)

    max_ev = max((x[3] for x in ev_list), default=0.0)
    treasure_score = max_ev * 100.0 + len(ev_list) * 8.0
    if data.get("beforeinfo_updated"):
        treasure_score += 20.0
    if danger["level"] == "RED":
        treasure_score -= 150.0
    elif danger["level"] == "YELLOW":
        treasure_score -= 25.0
    if not odds_map:
        treasure_score -= 80.0

    return {
        "place": scan_place, "race": rno, "date_str": scan_date_str, "data": data,
        "ranked": ranked, "notes": notes, "top_prob": top_prob, "ev_list": ev_list,
        "distortion": distortion, "danger": danger, "conf": conf, "odds_map": odds_map,
        "orig_exhibit": orig_data, "max_ev": max_ev, "treasure_score": treasure_score,
    }


class ProgressTracker:
    """読み込み進捗をリアルタイム％＋プログレスバーで見える化する共通ヘルパー"""

    def __init__(self, initial_label: str = "読み込みを準備中..."):
        self._fallback_text = None
        try:
            self._bar = st.progress(0, text=f"⏳ 0%｜{initial_label}")
            self._supports_text = True
        except TypeError:
            self._supports_text = False
            self._fallback_text = st.empty()
            self._fallback_text.info(f"⏳ 0%｜{initial_label}")
            self._bar = st.progress(0.0)

    def update(self, pct: int, label: str):
        p = max(0, min(100, int(round(pct))))
        msg = f"⏳ {p}%｜{label}"
        if self._supports_text:
            self._bar.progress(p, text=msg)
        else:
            if self._fallback_text is not None:
                self._fallback_text.info(msg)
            self._bar.progress(p / 100.0)

    def done(self, label: str = "読み込み完了！"):
        msg = f"✅ 100%｜{label}"
        if self._supports_text:
            self._bar.progress(100, text=msg)
        else:
            if self._fallback_text is not None:
                self._fallback_text.success(msg)
            self._bar.progress(1.0)
        time.sleep(0.15)
        self.clear()

    def clear(self):
        try:
            self._bar.empty()
        except Exception:
            pass
        if self._fallback_text is not None:
            try:
                self._fallback_text.empty()
            except Exception:
                pass


@st.cache_data(ttl=300, show_spinner=False)
def load_selection_profile_cached(weights_sig: str = "") -> dict:
    """毎日学習される selection_profile.json を0秒読込（未作成なら履歴から自動構築）"""
    prof = boat_ai.load_selection_profile()
    if prof.get("trained_races", 0) > 0:
        return prof
    if os.path.exists("race_history.json"):
        try:
            import auto_trainer
            with open("race_history.json", "r", encoding="utf-8") as f:
                hist = json.load(f)
            if isinstance(hist, list) and hist:
                w = boat_ai.load_weights()
                return auto_trainer.build_selection_profile(hist, w)
        except Exception:
            pass
    return prof


def _build_selection_item(
    date_str: str,
    place: str,
    rno: int,
    data: dict,
    odds_map: dict,
    weights: dict,
    sel_profile: dict,
    orig_data: dict = None,
) -> dict:
    """1レース分の予想・危険センサー・厳選スコアをまとめて生成"""
    orig_data = orig_data or {}
    ranked, trifecta_probs, notes = boat_ai.score_boats(
        data, [], weights=weights, orig_exhibit=orig_data
    )
    distortion = boat_ai.analyze_market_distortion(trifecta_probs, odds_map)
    top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
    ev_list = distortion["ev_picks"]
    danger = evaluate_danger_sensor(data, ranked, ev_list, odds_map)
    conf = compute_confidence(ranked, ev_list, odds_map, danger)
    sel = boat_ai.score_race_for_selection(
        data, ranked, trifecta_probs, odds_map=odds_map, danger=danger, selection_profile=sel_profile
    )
    r_key = f"{date_str}_{place}_{rno}"
    odds_move = analyze_odds_movement(r_key, odds_map) if odds_map else {
        "has_prev": False, "prev_time": "", "curr_time": "", "drops": [], "rises": [], "diff_map": {}
    }
    return {
        "place": place, "race": rno, "date_str": date_str, "data": data,
        "ranked": ranked, "notes": notes, "top_prob": top_prob, "ev_list": ev_list,
        "distortion": distortion, "danger": danger, "conf": conf, "odds_map": odds_map,
        "odds_move": odds_move, "orig_exhibit": orig_data,
        "max_ev": max((x[3] for x in ev_list), default=0.0),
        "sel": sel,
    }


def run_top10_all_scan(
    date_str: str,
    active_places: list,
    weights: dict,
    sel_profile: dict,
    check_live_odds: bool = True,
    include_finished: bool = False,
) -> dict:
    """全開催場を横断スキャンして『今日の厳選TOP10』を自動選別（リアルタイム％表示つき）"""
    t0 = time.time()
    pt = ProgressTracker(f"全{len(active_places)}場の出走表を読み込み中...")
    sc = get_shared_cache()
    bust_val = sc["bust_counter"]
    orig_store = st.session_state["orig_exhibit_store"]

    # Step 1 (0% -> 55%): 全開催場の出走表を取得＆一次スコア計算
    prelim = []
    finished_skipped = 0
    total_places = max(len(active_places), 1)
    dcache = boat_ai.load_daily_cache_file()
    has_today_cache = (dcache.get("date") == date_str)

    def _fetch_place_racelists(p_name: str):
        jcd_p = boat_ai.PLACES[p_name]
        out_rows = []
        for rno in range(1, 13):
            try:
                d = copy.deepcopy(cached_parse_racelist(date_str, jcd_p, rno))
                d["place"] = p_name
                out_rows.append((rno, d))
            except Exception:
                continue
        return p_name, out_rows

    done_p = 0
    # 朝キャッシュがある日は爆速、ない日も3並列で安定取得
    workers = 4 if has_today_cache else 3
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_fetch_place_racelists, p): p for p in active_places}
        for fut in as_completed(futs):
            done_p += 1
            p_name = futs[fut]
            pct = int(5 + 50 * (done_p / total_places))
            pt.update(pct, f"全場スキャン中：{p_name}（{done_p}/{total_places}場）")
            try:
                _, rows = fut.result()
                for rno, d in rows:
                    if not include_finished and boat_ai.is_race_finished_by_deadline(date_str, d.get("deadline", "")):
                        finished_skipped += 1
                        continue
                    r_key = f"{date_str}_{p_name}_{rno}"
                    saved_orig = orig_store.get(r_key, {})
                    item = _build_selection_item(
                        date_str, p_name, rno, d, {}, weights, sel_profile, saved_orig
                    )
                    prelim.append(item)
            except Exception:
                pass

    # 一次候補を厳選スコア順にソート（見送り候補は後ろへ）
    prelim.sort(key=lambda x: (1 if x["sel"]["is_qualified"] else 0, x["sel"]["selection_score"]), reverse=True)

    # Step 2 (55% -> 95%): 上位候補に直前情報＋最新オッズを反映してガミり最終判定
    final_items = []
    if check_live_odds and prelim:
        # 上位24レースをライブ確認（赤信号やガミり地雷を落としてもTOP10が残るように余裕を持つ）
        refine_targets = [it for it in prelim if it["sel"]["selection_score"] >= 48.0][:24]
        total_ref = max(len(refine_targets), 1)
        done_ref = 0

        def _refine_one(it_obj: dict):
            p_n = it_obj["place"]
            r_n = it_obj["race"]
            jcd_r = boat_ai.PLACES[p_n]
            d_live = copy.deepcopy(it_obj["data"])
            try:
                bef = cached_parse_beforeinfo(date_str, jcd_r, r_n, bust=bust_val)
                d_live["weather"] = bef["weather"]
                d_live["beforeinfo_updated"] = bef["updated"]
                for b in d_live["boats"]:
                    num = b["boat"]
                    if num in bef["exhibit"]:
                        b.update(bef["exhibit"][num])
                    if num in bef["start_display"]:
                        b.update(bef["start_display"][num])
            except Exception:
                d_live["beforeinfo_updated"] = False
            o_live = cached_fetch_trifecta_odds(date_str, jcd_r, r_n, bust=bust_val)
            return _build_selection_item(
                date_str, p_n, r_n, d_live, o_live, weights, sel_profile, it_obj.get("orig_exhibit", {})
            )

        with ThreadPoolExecutor(max_workers=3) as ex:
            futs = {ex.submit(_refine_one, it): it for it in refine_targets}
            for fut in as_completed(futs):
                done_ref += 1
                it_orig = futs[fut]
                pct = int(55 + 40 * (done_ref / total_ref))
                pt.update(pct, f"オッズ＆ガミり最終判定：{it_orig['place']} {it_orig['race']}R（{done_ref}/{total_ref}）")
                try:
                    final_items.append(fut.result())
                except Exception:
                    final_items.append(it_orig)
    else:
        final_items = prelim[:20]

    qualified = [it for it in final_items if it["sel"]["is_qualified"]]
    qualified.sort(key=lambda x: x["sel"]["selection_score"], reverse=True)
    top10 = qualified[:10]

    if top10:
        _register_scan_items_to_predict_cache(top10)

    pt.done(f"厳選TOP10 選別完了（対象{len(prelim)}R → 厳選{len(top10)}R）")
    return {
        "date_str": date_str,
        "scanned_races": len(prelim),
        "scanned_places": len(active_places),
        "qualified_count": len(qualified),
        "finished_skipped": finished_skipped,
        "items": top10,
        "live_odds_checked": check_live_odds,
        "elapsed": round(time.time() - t0, 1),
        "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
    }


def run_venue_top5_scan(
    date_str: str,
    place: str,
    weights: dict,
    sel_profile: dict,
    force_refresh: bool = False,
    include_finished: bool = False,
) -> dict:
    """1会場の全12Rを精査し、厳選基準を満たすレースだけ最大5R抽出（無理な数合わせなし・％表示つき）"""
    t0 = time.time()
    jcd = boat_ai.PLACES[place]
    sc = get_shared_cache()
    if force_refresh:
        sc["bust_counter"] += 1
    bust_val = sc["bust_counter"]
    orig_store = st.session_state["orig_exhibit_store"]

    pt = ProgressTracker(f"{place} の出走表（1R〜12R）を取得中...")
    base_map = {}

    def _get_base(rno):
        d = copy.deepcopy(cached_parse_racelist(date_str, jcd, rno))
        d["place"] = place
        return rno, d

    done_b = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(_get_base, r): r for r in range(1, 13)}
        for fut in as_completed(futs):
            done_b += 1
            pt.update(int(5 + 25 * (done_b / 12)), f"{place} 出走表を取得中… ({done_b}/12R)")
            try:
                rno, d = fut.result()
                base_map[rno] = d
            except Exception:
                pass

    target_rnos = []
    finished_skipped = 0
    for rno in sorted(base_map.keys()):
        if not include_finished and boat_ai.is_race_finished_by_deadline(date_str, base_map[rno].get("deadline", "")):
            finished_skipped += 1
            continue
        target_rnos.append(rno)

    all_items = []
    done_r = 0
    total_r = max(len(target_rnos), 1)

    def _eval_one(rno, d_base):
        d_live = copy.deepcopy(d_base)
        try:
            bef = cached_parse_beforeinfo(date_str, jcd, rno, bust=bust_val)
            d_live["weather"] = bef["weather"]
            d_live["beforeinfo_updated"] = bef["updated"]
            for b in d_live["boats"]:
                num = b["boat"]
                if num in bef["exhibit"]:
                    b.update(bef["exhibit"][num])
                if num in bef["start_display"]:
                    b.update(bef["start_display"][num])
        except Exception:
            d_live["beforeinfo_updated"] = False
        o_live = cached_fetch_trifecta_odds(date_str, jcd, rno, bust=bust_val)
        r_key = f"{date_str}_{place}_{rno}"
        saved_orig = orig_store.get(r_key, {})
        return _build_selection_item(date_str, place, rno, d_live, o_live, weights, sel_profile, saved_orig)

    if target_rnos:
        with ThreadPoolExecutor(max_workers=2) as ex:
            futs = {ex.submit(_eval_one, rno, base_map[rno]): rno for rno in target_rnos}
            for fut in as_completed(futs):
                done_r += 1
                pct = int(30 + 65 * (done_r / total_r))
                pt.update(pct, f"{place} 厳選判定中… ({done_r}/{total_r}R)")
                try:
                    all_items.append(fut.result())
                except Exception:
                    pass

    qualified = [it for it in all_items if it["sel"]["is_qualified"]]
    qualified.sort(key=lambda x: x["sel"]["selection_score"], reverse=True)
    # 最大5レース（基準未満は無理に数合わせしない！）
    picked = qualified[:5]
    skipped = [it for it in all_items if not it["sel"]["is_qualified"]]
    skipped.sort(key=lambda x: x["race"])

    if all_items:
        _register_scan_items_to_predict_cache(all_items)

    pt.done(f"{place} の厳選完了（{len(picked)}R 選出）")
    return {
        "date_str": date_str,
        "place": place,
        "total_scanned": len(all_items),
        "qualified_total": len(qualified),
        "finished_skipped": finished_skipped,
        "items": picked,
        "skipped": skipped,
        "elapsed": round(time.time() - t0, 1),
        "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
    }


def run_balanced_scan(scan_date_str: str, scan_place: str, target_rs: list, weights: dict, force_refresh: bool = False) -> tuple:
    jcd = boat_ai.PLACES[scan_place]
    t0 = time.time()
    sc = get_shared_cache()
    if force_refresh:
        sc["bust_counter"] += 1
    bust_val = sc["bust_counter"]
    pt = ProgressTracker(f"{scan_place} の出走表（土台）を準備中...")

    base_map = {}
    cache_hits = 0

    def _get_base(rno):
        was_daily = boat_ai.get_cached_racelist(scan_date_str, jcd, rno) is not None
        d = cached_parse_racelist(scan_date_str, jcd, rno)
        return rno, d, was_daily

    done_b = 0
    tot_t = max(len(target_rs), 1)
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {ex.submit(_get_base, rno): rno for rno in target_rs}
        for f in as_completed(futs):
            done_b += 1
            pt.update(int(5 + 20 * (done_b / tot_t)), f"{scan_place} の出走表を取得中… ({done_b}/{tot_t})")
            try:
                rno, d, was_daily = f.result()
                base_map[rno] = d
                if was_daily:
                    cache_hits += 1
            except Exception:
                pass

    missing_base = [r for r in target_rs if r not in base_map]
    for rno in missing_base:
        try:
            pt.update(25, f"{scan_place} {rno}R の出走表を再取得中...")
            base_map[rno] = cached_parse_racelist(scan_date_str, jcd, rno)
            time.sleep(0.4)
        except Exception:
            pass

    pt.update(28, f"{scan_place} の最新オッズ＆展示をチェック開始...")

    found_map = {}
    done_cnt = 0
    total_cnt = max(len(base_map), 1)
    orig_store = st.session_state["orig_exhibit_store"]

    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_map = {}
        for rno in sorted(base_map.keys()):
            r_key = f"{scan_date_str}_{scan_place}_{rno}"
            saved_orig = orig_store.get(r_key, {})
            fut = ex.submit(
                _scan_one_race_worker,
                scan_date_str, jcd, scan_place, rno, weights, saved_orig, base_map[rno], bust_val,
            )
            fut_map[fut] = rno

        for fut in as_completed(fut_map):
            done_cnt += 1
            pct = int(28 + 64 * (done_cnt / total_cnt))
            pt.update(pct, f"{scan_place} の最新オッズ＆展示をチェック中… ({done_cnt}/{total_cnt})")
            try:
                item = fut.result()
                r_key = f"{scan_date_str}_{scan_place}_{item['race']}"
                item["odds_move"] = analyze_odds_movement(r_key, item["odds_map"])
                found_map[item["race"]] = item
            except Exception:
                pass

    missing_scan = [r for r in sorted(base_map.keys()) if r not in found_map]
    for rno in missing_scan:
        try:
            pt.update(95, f"取りこぼし回収中：{scan_place} {rno}R...")
            r_key = f"{scan_date_str}_{scan_place}_{rno}"
            saved_orig = orig_store.get(r_key, {})
            item = _scan_one_race_worker(
                scan_date_str, jcd, scan_place, rno, weights, saved_orig, base_map[rno], bust_val
            )
            item["odds_move"] = analyze_odds_movement(r_key, item["odds_map"])
            found_map[rno] = item
            time.sleep(0.4)
        except Exception:
            pass

    pt.done(f"{scan_place} スキャン完了！")

    found_items = list(found_map.values())
    found_items.sort(key=lambda x: x["treasure_score"], reverse=True)
    elapsed = round(time.time() - t0, 1)
    return found_items, elapsed, cache_hits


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
brain_tag = f"★ PRO · 学習済 {trained_n}R" if trained_n > 0 else "★ PRO · AI ANALYTICS"

st.markdown(
    f'<div class="brand-bar">'
    f'<div class="brand-left">'
    f'<div class="brand-emblem">BA</div>'
    f'<div><div class="brand-title">BOAT <span class="brand-accent">AI</span></div>'
    f'<div class="brand-sub">AI-DRIVEN BOAT RACING ANALYTICS</div></div>'
    f'</div>'
    f'<div class="brand-tag">{brain_tag}</div>'
    f'</div>',
    unsafe_allow_html=True,
)


@st.cache_data(ttl=300, show_spinner=False)
def load_venue_ranking_data(weights_sig: str = "") -> dict:
    """venue_ranking.json を0秒読込（未作成ならライブ集計キャッシュ or race_history.json から即集計）"""
    sc_rank = get_shared_cache().get("live_venue_ranking")
    if isinstance(sc_rank, dict) and (sc_rank.get("by_date") or sc_rank.get("cumulative")):
        return sc_rank

    rank_path = "venue_ranking.json"
    if os.path.exists(rank_path):
        try:
            with open(rank_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and (data.get("by_date") or data.get("cumulative")):
                return data
        except Exception:
            pass

    hist_path = "race_history.json"
    if os.path.exists(hist_path):
        try:
            import auto_trainer
            with open(hist_path, "r", encoding="utf-8") as f:
                hist = json.load(f)
            if isinstance(hist, list) and hist:
                w = boat_ai.load_weights()
                return auto_trainer.build_venue_ranking(hist, w)
        except Exception:
            pass
    return {}


def render_lux_ranking_hero(ai_weights: dict, max_rows: int = 4):
    """⑦イメージ完全再現：漆黒×ゴールド見出しのフラッグシップ全場ランキングカード"""
    w_sig = f"{ai_weights.get('trained_races', 0)}_{ai_weights.get('last_updated', '')}"
    ranking = load_venue_ranking_data(w_sig)
    dates = ranking.get("dates", []) if ranking else []

    if not dates:
        st.markdown(
            '<div class="lux-card">'
            '<div class="lux-card-head">'
            '<div><div class="lux-head-title">全場ランキング</div>'
            '<div class="lux-head-sub">ALL-VENUE PERFORMANCE RANKING</div></div>'
            '<div class="lux-head-ico">🏆</div>'
            '</div>'
            '<div class="lux-card-body">'
            '<div style="text-align:center;padding:6px 4px 2px 4px;font-size:12.5px;color:#6E675C;font-weight:700;line-height:1.65;">'
            'まだ全場ランキングが未集計です。<br>下のボタンから直近開催日の本物データを今すぐ集計できます。'
            '</div></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("直近の開催日から全場ランキングを今すぐ集計する", type="primary", use_container_width=True, key="btn_fetch_live_ranking"):
            pt_rank = ProgressTracker("直近開催日のレース場を確認中...")
            try:
                import auto_trainer
                from concurrent.futures import ThreadPoolExecutor, as_completed
                now_j = datetime.datetime.now(JST)
                collected = []
                used_date = None
                for days_back in (1, 2, 3, 0):
                    d_str = (now_j - datetime.timedelta(days=days_back)).strftime("%Y%m%d")
                    pt_rank.update(10, f"{d_str[4:6]}/{d_str[6:]} の開催場を確認中...")
                    places = auto_trainer.fetch_active_places(d_str)
                    if not places:
                        continue
                    target_places = places[:6]
                    got_day = []
                    done_vp = 0
                    tot_vp = max(len(target_places), 1)
                    with ThreadPoolExecutor(max_workers=3) as ex:
                        futs = {
                            ex.submit(auto_trainer._collect_venue_races, d_str, p, set(), ai_weights): p
                            for p in target_places
                        }
                        for fut in as_completed(futs):
                            done_vp += 1
                            p_nm = futs[fut]
                            pt_rank.update(int(15 + 75 * (done_vp / tot_vp)), f"結果を集計中：{p_nm}（{done_vp}/{tot_vp}場）")
                            try:
                                recs = fut.result()
                                if recs:
                                    got_day.extend(recs)
                            except Exception:
                                pass
                    if got_day:
                        collected = got_day
                        used_date = d_str
                        break
                if collected:
                    pt_rank.update(95, "ランキング表を作成中...")
                    live_ranking = auto_trainer.build_venue_ranking(collected, ai_weights)
                    get_shared_cache()["live_venue_ranking"] = live_ranking
                    try:
                        auto_trainer.save_venue_ranking(live_ranking, "venue_ranking.json")
                    except Exception:
                        pass
                    pt_rank.done("全場ランキング集計完了！")
                    st.success(f"{used_date[4:6]}/{used_date[6:]} の実データ（{len(collected)}R）から全場ランキングを集計しました！")
                    st.rerun()
                else:
                    pt_rank.clear()
                    st.info("現在は公式サイトのメンテナンス時間帯または終了レース未公開のため取得できませんでした。朝以降にもう一度お試しください。")
            except Exception as e:
                pt_rank.clear()
                st.error(f"集計エラー：{e}")
        return

    latest_d = dates[0]
    rows = ranking.get("by_date", {}).get(latest_d, []) or ranking.get("cumulative", [])
    if not rows:
        return

    tot_r = sum(r["races"] for r in rows)
    tot_th = sum(r["top_hits"] for r in rows)
    tot_tc = sum(r["top_cost"] for r in rows)
    tot_tr = sum(r["top_return"] for r in rows)
    tot_hr = (tot_th / tot_r * 100.0) if tot_r > 0 else 0.0
    tot_roi = (tot_tr / tot_tc * 100.0) if tot_tc > 0 else 0.0

    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    max_hr = max((r["top_hit_rate"] for r in rows), default=50.0)
    rows_html = []
    for idx, r in enumerate(rows[:max_rows], start=1):
        ico = medals.get(idx, f"{idx}位")
        bar_w = max(12, min(100, int(r["top_hit_rate"] / max(max_hr, 1.0) * 100)))
        rows_html.append(
            f'<div class="lux-rank-row">'
            f'<div class="lux-rank-left">'
            f'<span class="lux-rank-ico">{ico}</span>'
            f'<span class="lux-rank-place">{r["place"]}</span>'
            f'</div>'
            f'<div class="lux-rank-right">'
            f'<div class="lux-rank-nums">'
            f'<span>的中 {r["top_hit_rate"]:.0f}%</span>'
            f'<span style="color:#8C651B;">回収 {r["top_roi"]:.0f}%</span>'
            f'</div>'
            f'<div class="lux-rank-bar-track"><div class="lux-rank-bar-fill" style="width:{bar_w}%;"></div></div>'
            f'</div></div>'
        )

    d_lbl = f"{int(latest_d[4:6])}/{int(latest_d[6:])} 全{len(rows)}場 · {tot_r}R集計"
    st.markdown(
        f'<div class="lux-card">'
        f'<div class="lux-card-head">'
        f'<div><div class="lux-head-title">全場ランキング</div>'
        f'<div class="lux-head-sub">ALL-VENUE PERFORMANCE · {d_lbl}</div></div>'
        f'<div class="lux-head-ico">🏆</div>'
        f'</div>'
        f'<div class="lux-card-body">'
        f'<div class="lux-kpi-grid">'
        f'<div class="lux-kpi-cell"><span class="lux-kpi-lbl">的中率</span><span class="lux-kpi-val">{tot_hr:.0f}%</span><span class="lux-kpi-up">↗</span></div>'
        f'<div class="lux-kpi-cell"><span class="lux-kpi-lbl">回収率</span><span class="lux-kpi-val">{tot_roi:.0f}%</span><span class="lux-kpi-up">↗</span></div>'
        f'</div>'
        f'{"".join(rows_html)}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def render_venue_ranking_panel(ai_weights: dict):
    """素人目でも1秒でわかる 会場別 的中数・的中率ランキング"""
    w_sig = f"{ai_weights.get('trained_races', 0)}_{ai_weights.get('last_updated', '')}"
    ranking = load_venue_ranking_data(w_sig)

    has_rank_data = bool(ranking and ranking.get("dates"))
    with st.expander("🏆 全場ランキング（的中数・的中率をひと目比較）", expanded=has_rank_data):
        if not ranking or not ranking.get("dates"):
            st.caption("毎晩23:15の自動学習が終わると、ここに全場の的中数＆的中率ランキングが自動表示されます。")
            return

        dates = ranking["dates"]
        latest_d = dates[0]
        latest_fmt = f"{int(latest_d[4:6])}/{int(latest_d[6:])}"
        scope = pick_chips(
            "表示期間",
            [f"最新日（{latest_fmt}）", "直近累計（全履歴）"],
            f"最新日（{latest_fmt}）",
            key="chips_venue_rank_scope",
        )

        if scope.startswith("直近累計"):
            rows = ranking.get("cumulative", [])
            sub_lbl = f"全{len(dates)}日分・計{ranking.get('total_races', 0)}R"
        else:
            sel_date = latest_d
            if len(dates) > 1:
                sel_date = st.selectbox(
                    "日付をえらぶ",
                    dates,
                    index=0,
                    format_func=lambda d: f"{d[:4]}/{d[4:6]}/{d[6:]}（最新日）" if d == latest_d else f"{d[:4]}/{d[4:6]}/{d[6:]}",
                    key="sel_venue_rank_date",
                )
            rows = ranking.get("by_date", {}).get(sel_date, [])
            total_d = sum(r.get("races", 0) for r in rows)
            sub_lbl = f"{int(sel_date[4:6])}/{int(sel_date[6:])} 全{len(rows)}場・計{total_d}R"

        if not rows:
            st.caption("この日のランキングデータはまだありません。")
            return

        tot_r = sum(r["races"] for r in rows)
        tot_th = sum(r["top_hits"] for r in rows)
        tot_tc = sum(r["top_cost"] for r in rows)
        tot_tr = sum(r["top_return"] for r in rows)
        tot_hr = (tot_th / tot_r * 100.0) if tot_r > 0 else 0.0
        tot_roi = (tot_tr / tot_tc * 100.0) if tot_tc > 0 else 0.0
        tot_cls = "alloc-v alloc-v-pos" if tot_roi >= 100.0 else "alloc-v"

        st.markdown(
            f'<div class="panel-label" style="margin-top:4px;">'
            f'<span>的中数が多い順（6点予想ベース）</span>'
            f'<span class="panel-sub">{sub_lbl}</span>'
            f'</div>'
            f'<div class="alloc-summary" style="margin-top:4px;">'
            f'<div><div class="alloc-k">全体的中数</div><div class="alloc-v">{tot_th}/{tot_r}R</div></div>'
            f'<div><div class="alloc-k">全体的中率</div><div class="alloc-v">{tot_hr:.1f}%</div></div>'
            f'<div><div class="alloc-k">全体回収率</div><div class="{tot_cls}">{tot_roi:.1f}%</div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        max_hr = max((r["top_hit_rate"] for r in rows), default=50.0)
        for idx, r in enumerate(rows, start=1):
            rank_ico = medals.get(idx, f"{idx}位")
            bar_w = min(100, int(r["top_hit_rate"] / max(max_hr, 1.0) * 100))
            roi_color = "#059669" if r["top_roi"] >= 100.0 else "#DC2626"
            ev_txt = (
                f"お宝 {r['ev_hits']}/{r['ev_bet_races']}R（回収{r['ev_roi']:.0f}%）"
                if r["ev_bet_races"] > 0 else "お宝 見送りのみ"
            )
            row_cls = "wt-racer wt-racer-honmei" if idx <= 3 else "wt-racer"
            st.markdown(
                f'<div class="{row_cls}" style="padding:10px 12px;margin-bottom:7px;">'
                f'<div class="wt-racer-top">'
                f'<div style="display:flex;align-items:center;gap:7px;">'
                f'<span style="font-size:15px;font-weight:900;min-width:28px;">{rank_ico}</span>'
                f'<span class="racer-name" style="font-size:14.5px;">{r["place"]}</span>'
                f'<span class="class-tag">{r["races"]}R</span>'
                f'</div>'
                f'<div style="text-align:right;flex-shrink:0;">'
                f'<span style="font-size:16px;font-weight:900;color:#141519;">{r["top_hits"]}的中</span>'
                f'<span style="font-size:12.5px;font-weight:900;color:#966D1B;margin-left:6px;">{r["top_hit_rate"]:.1f}%</span>'
                f'</div></div>'
                f'<div class="bar-track" style="margin:6px 0 5px 0;"><div class="bar-fill" style="width:{bar_w}%;"></div></div>'
                f'<div style="display:flex;justify-content:space-between;font-size:11.5px;color:#5C564D;font-weight:700;">'
                f'<span>6点回収率 <b style="color:{roi_color};">{r["top_roi"]:.1f}%</b></span>'
                f'<span>{ev_txt}</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        if ranking.get("updated_at"):
            st.caption(f"※ 最終集計：{ranking['updated_at']}（1点100円換算・自動学習データより）")


MODE_TO_LABEL = {
    "predict": "レース予想",
    "top10": "厳選TOP10",
    "scanner": "お宝探し",
    "backtest": "答え合わせ",
    "brain": "AI脳みそ",
}
LABEL_TO_MODE = {v: k for k, v in MODE_TO_LABEL.items()}


def set_mode(m: str):
    st.session_state["active_mode"] = m
    st.session_state["nav_mode_pills"] = MODE_TO_LABEL.get(m, "レース予想")


if "nav_mode_pills" not in st.session_state or st.session_state.get("nav_mode_pills") not in LABEL_TO_MODE:
    st.session_state["nav_mode_pills"] = MODE_TO_LABEL.get(st.session_state["active_mode"], "レース予想")

picked_nav = pick_chips(
    "メニュー",
    list(MODE_TO_LABEL.values()),
    st.session_state["nav_mode_pills"],
    key="nav_mode_pills",
)
new_mode = LABEL_TO_MODE.get(picked_nav, st.session_state["active_mode"])
if new_mode != st.session_state["active_mode"]:
    st.session_state["active_mode"] = new_mode
    st.rerun()

today_jst = datetime.datetime.now(JST).date()
active_mode = st.session_state["active_mode"]


# ============================================================
# モード1：🎯 レース予想（1枚選ぶだけで自動一発反映）
# ============================================================
if active_mode == "predict":
    picked_date = st.session_state.get("single_date", today_jst)
    place = render_place_selector(picked_date, "selected_place", "pred", "① 開催中のレース場")
    date_str = picked_date.strftime("%Y%m%d")

    with st.expander("別の日付・注目艇・AI設定", expanded=False):
        new_date = st.date_input("開催日（変更するとその日の開催場に自動切替）", value=picked_date, key="single_date")
        date_str = new_date.strftime("%Y%m%d")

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

    st.markdown(
        '<div class="panel-label"><span>② レース番号（ワンタップ）</span><span class="panel-sub">1R 〜 12R</span></div>',
        unsafe_allow_html=True,
    )
    race = pick_chips(
        "レース番号", list(range(1, 13)), st.session_state["race_no"],
        key="chips_race_no", fmt_fn=lambda r: f"{r}R",
    )
    st.session_state["race_no"] = race

    current_race_key = f"{date_str}_{place}_{race}"
    cached_for_current = _get_predict_cache(current_race_key)

    # すでに読込済のレース一覧をさりげなく表示
    cached_same_place = sorted(
        int(k.split("_")[2])
        for k in get_shared_cache()["predict"].keys()
        if k.startswith(f"{date_str}_{place}_")
    )
    if cached_same_place:
        st.caption(f"⚡ {place} 読込済（タップで0秒表示）：" + "・".join(f"{r}R" for r in cached_same_place))

    if cached_for_current:
        btn_label = f"🔄 {place} {race}R を最新オッズ＆展示で再取得（読込済）"
        btn_type = "secondary"
    else:
        btn_label = f"{place} {race}R を予想する"
        btn_type = "primary"

    run_btn = st.button(btn_label, type=btn_type, use_container_width=True)

    if run_btn:
        jcd = boat_ai.PLACES[place]
        race_key_new = current_race_key
        saved_orig = st.session_state["orig_exhibit_store"].get(race_key_new, {})
        sc = get_shared_cache()
        if cached_for_current:
            sc["bust_counter"] += 1
        bust_val = sc["bust_counter"]

        pt = ProgressTracker(f"{place} {race}R の出走表を取得中...")
        try:
            pt.update(12, f"{place} {race}R の出走表を取得中...")
            data = copy.deepcopy(cached_parse_racelist(date_str, jcd, race))
            data["place"] = place
        except Exception as e:
            pt.clear()
            st.error(f"出走表を取得できませんでした（開催日や場を確認してください）：{e}")
            st.stop()

        pt.update(34, f"{place} {race}R の直前展示・気象データを取得中...")
        max_attempts = 4 if use_retry else 1
        before = None
        wait_box = st.empty()
        for attempt in range(1, max_attempts + 1):
            try:
                if attempt > 1:
                    sc["bust_counter"] += 1
                    bust_val = sc["bust_counter"]
                before = cached_parse_beforeinfo(date_str, jcd, race, bust=bust_val)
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

        pt.update(58, f"{place} {race}R の最新3連単オッズを取得中...")
        odds_map = cached_fetch_trifecta_odds(date_str, jcd, race, bust=bust_val)

        pt.update(76, "AIスコア・期待値・危険センサーを計算中...")
        ranked, trifecta_probs, notes = boat_ai.score_boats(
            data, boaters_labels, weights=ai_weights, orig_exhibit=saved_orig
        )
        distortion = boat_ai.analyze_market_distortion(trifecta_probs, odds_map)
        top_prob = sorted(trifecta_probs.items(), key=lambda x: x[1], reverse=True)[:6]
        ev_list = distortion["ev_picks"]
        danger = evaluate_danger_sensor(data, ranked, ev_list, odds_map)
        odds_move = analyze_odds_movement(race_key_new, odds_map)

        ai_report = ""
        if use_ai:
            pt.update(88, "Gemini AI が水質・体重・壁の厚さ・展開を推理中...")
            prompt = gemini_analyst.build_prompt(
                data, ranked, notes, top_prob, ev_list, odds_map, boaters_labels, distortion, ai_weights, saved_orig
            )
            ai_report = gemini_analyst.ask_gemini(prompt)
        pt.done(f"{place} {race}R の予想が完了しました！")

        new_res = {
            "place": place, "race": race, "date_str": date_str, "data": data,
            "ranked": ranked, "notes": notes, "top_prob": top_prob, "ev_list": ev_list,
            "distortion": distortion, "danger": danger, "odds_move": odds_move,
            "odds_map": odds_map, "orig_exhibit": saved_orig, "boaters": boaters_labels,
            "use_ai": use_ai, "ai_report": ai_report,
            "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
        }
        st.session_state["last_result"] = new_res
        _save_predict_cache(race_key_new, new_res)
    elif cached_for_current:
        # 選択した場・レースが既に読込済なら0秒で即表示！
        st.session_state["last_result"] = cached_for_current

    res = st.session_state.get("last_result")
    if not res:
        render_lux_ranking_hero(ai_weights, max_rows=4)

        # ⑦イメージ再現：本物データがある場合のみ「AI推奨レース」カードを直下に表示（ダミーは一切出さない）
        feat = get_shared_cache().get("featured_race")
        if feat and feat.get("date_str") == date_str and feat.get("ranked"):
            f_data = feat["data"]
            f_ranked = feat["ranked"]
            f_ev = feat.get("ev_list") or []
            f_odds = feat.get("odds_map") or {}
            f_danger = feat.get("danger") or {}
            f_title = f"{feat['place']} {feat['race']}R"
            f_sub_parts = []
            f_rt = f_data.get("title") or f_data.get("race_title")
            if f_rt:
                f_sub_parts.append(str(f_rt)[:16])
            if f_data.get("deadline"):
                f_sub_parts.append(f"{f_data['deadline']}締切")
            f_sub = " | ".join(f_sub_parts) if f_sub_parts else f"{date_str[4:6]}/{date_str[6:]} 開催"
            f_top1_p = f_ranked[0]["win_prob"] if f_ranked else 0.0
            if f_danger.get("level") == "RED":
                f_pill, f_pcls = "CAUTION · 見送り寄り", "lux-conf-pill lux-conf-pill-red"
            elif f_ev and f_top1_p >= 0.55:
                f_pill, f_pcls = "AI CONFIDENCE: S", "lux-conf-pill"
            elif f_ev:
                f_pill, f_pcls = "AI CONFIDENCE: A", "lux-conf-pill"
            else:
                f_pill, f_pcls = "AI CONFIDENCE: B", "lux-conf-pill lux-conf-pill-skip"

            f_by_boat = {r["boat"]: r for r in f_ranked}
            f_grid = []
            for b_no in range(1, 7):
                rb = f_by_boat.get(b_no)
                if rb:
                    sname = (rb["name"].split()[0] if rb["name"].split() else rb["name"])[:5]
                    f_grid.append(
                        f'<div class="lux-6cell">'
                        f'{boat_badge(b_no, True)}'
                        f'<span class="lux-6name">{sname}</span>'
                        f'</div>'
                    )
            f_focus = []
            f_roles = ["本命", "対抗", "穴推奨", "押さえ"]
            if f_ev:
                for idx_e, item in enumerate(f_ev[:4]):
                    if isinstance(item, dict):
                        b1, b2, b3 = [int(x) for x in str(item["combo"]).split("-")]
                        o_val = float(item.get("odds", 0.0))
                    else:
                        c_tup, _p, o_val, _ev = item
                        b1, b2, b3 = c_tup
                    odd_txt = f"{o_val:.1f}倍" if o_val and o_val > 0 else "オッズ集計前"
                    f_focus.append(
                        f'<div class="lux-focus-row">'
                        f'{combo_html(b1, b2, b3)}'
                        f'<span><span class="lux-focus-odd">{odd_txt}</span>'
                        f'<span class="lux-focus-role">（{f_roles[min(idx_e, 3)]}）</span></span>'
                        f'</div>'
                    )
            else:
                f_top_prob = feat.get("top_prob") or []
                f_combos = [c for c, _p in f_top_prob[:4]]
                if not f_combos and len(f_ranked) >= 4:
                    f_top3 = [r["boat"] for r in f_ranked[:4]]
                    f_combos = [
                        (f_top3[0], f_top3[1], f_top3[2]),
                        (f_top3[0], f_top3[1], f_top3[3]),
                        (f_top3[0], f_top3[2], f_top3[1]),
                        (f_top3[1], f_top3[0], f_top3[2]),
                    ]
                for idx_c, (b1, b2, b3) in enumerate(f_combos[:4]):
                    odd_v = f_odds.get((b1, b2, b3), 0.0)
                    odd_txt = f"{odd_v:.1f}倍" if odd_v and odd_v > 0 else "オッズ集計前"
                    f_focus.append(
                        f'<div class="lux-focus-row">'
                        f'{combo_html(b1, b2, b3)}'
                        f'<span><span class="lux-focus-odd">{odd_txt}</span>'
                        f'<span class="lux-focus-role">（{f_roles[min(idx_c, 3)]}）</span></span>'
                        f'</div>'
                    )
            f_focus_html = (
                f'<div class="lux-focus-box">'
                f'<div class="lux-focus-head"><span class="lux-focus-title">AI推奨 3連単 フォーカス</span><span class="lux-focus-tag">3連単</span></div>'
                f'{"".join(f_focus)}</div>'
            ) if f_focus else ""
            f_note = f"展開予想：{f_ranked[0]['boat']}号艇（{f_ranked[0]['name'].split()[0]}）軸。対抗{f_ranked[1]['boat']}号艇。" if len(f_ranked) >= 2 else ""
            st.markdown(
                f'<div class="lux-race-card">'
                f'<div class="lux-race-top">'
                f'<div><div class="lux-race-title">AI推奨レース · {f_title}</div><div class="lux-race-sub">{f_sub}</div></div>'
                f'<span class="{f_pcls}">{f_pill}</span>'
                f'</div>'
                f'<div class="lux-6grid">{"".join(f_grid)}</div>'
                f'{f_focus_html}'
                f'<div style="margin-top:9px;padding:7px 10px;background:#F7F3EA;border-radius:10px;font-size:11.5px;color:#5A5347;font-weight:700;">{f_note}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button(f"{f_title} の詳細分析を開く", use_container_width=True, key="btn_open_featured_race"):
                st.session_state["selected_place"] = feat["place"]
                st.session_state["race_no"] = feat["race"]
                st.session_state["last_result"] = feat
                st.rerun()
        else:
            if st.button(f"{place} の本日AI推奨レースを自動ピックアップ（本物データ）", use_container_width=True, key="btn_pick_featured_race"):
                jcd_f = boat_ai.PLACES[place]
                pt_f = ProgressTracker(f"{place} の本日レースから期待値TOPを検索中...")
                best_feat = None
                best_score = -999.0
                fallback_feat = None
                fallback_score = -999.0
                bust_f = get_shared_cache()["bust_counter"]
                sel_prof_f = load_selection_profile_cached(f"{ai_weights.get('trained_races', 0)}")
                for r_try in range(1, 13):
                    pt_f.update(int(5 + 90 * (r_try / 12)), f"{place} {r_try}R を解析中… ({r_try}/12R)")
                    try:
                        d_try = copy.deepcopy(cached_parse_racelist(date_str, jcd_f, r_try))
                        d_try["place"] = place
                        is_fin = boat_ai.is_race_finished_by_deadline(date_str, d_try.get("deadline", ""))
                        try:
                            b_try = cached_parse_beforeinfo(date_str, jcd_f, r_try, bust=bust_f)
                            d_try["weather"] = b_try["weather"]
                            d_try["beforeinfo_updated"] = b_try["updated"]
                            for b in d_try["boats"]:
                                num = b["boat"]
                                if num in b_try["exhibit"]:
                                    b.update(b_try["exhibit"][num])
                                if num in b_try["start_display"]:
                                    b.update(b_try["start_display"][num])
                        except Exception:
                            d_try["beforeinfo_updated"] = False
                        o_try = cached_fetch_trifecta_odds(date_str, jcd_f, r_try, bust=bust_f)
                        rk_try, tri_try, nt_try = boat_ai.score_boats(d_try, [], weights=ai_weights)
                        dist_try = boat_ai.analyze_market_distortion(tri_try, o_try)
                        top_p_try = sorted(tri_try.items(), key=lambda x: x[1], reverse=True)[:6]
                        ev_try = dist_try["ev_picks"]
                        dg_try = evaluate_danger_sensor(d_try, rk_try, ev_try, o_try)
                        sel_try = boat_ai.score_race_for_selection(d_try, rk_try, tri_try, o_try, dg_try, sel_prof_f)
                        sc_val = sel_try["selection_score"] + (15.0 if sel_try["is_qualified"] else -30.0)
                        cand_feat = {
                            "date_str": date_str, "place": place, "race": r_try,
                            "data": d_try, "ranked": rk_try, "notes": nt_try,
                            "top_prob": top_p_try,
                            "ev_list": ev_try, "odds_map": o_try,
                            "distortion": dist_try,
                            "danger": dg_try,
                            "sel": sel_try,
                            "odds_move": {"has_prev": False, "drops": [], "rises": [], "diff_map": {}},
                            "orig_exhibit": {}, "boaters": [], "use_ai": False, "ai_report": "",
                            "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
                        }
                        if is_fin:
                            if sc_val > fallback_score:
                                fallback_score = sc_val
                                fallback_feat = cand_feat
                            continue
                        if sc_val > best_score:
                            best_score = sc_val
                            best_feat = cand_feat
                        if sel_try["is_qualified"] and sel_try["selection_score"] >= 78.0:
                            break
                    except Exception:
                        continue
                picked_feat = best_feat or fallback_feat
                if picked_feat:
                    pt_f.done(f"{place} {picked_feat['race']}R をピックアップしました！")
                    get_shared_cache()["featured_race"] = picked_feat
                    _save_predict_cache(f"{date_str}_{place}_{picked_feat['race']}", picked_feat)
                    st.rerun()
                else:
                    pt_f.clear()
                    st.info(f"{date_str[4:6]}/{date_str[6:]} の {place} は開催データ公開前（または非開催）のため取得できませんでした。")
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
        danger = res.get("danger") or evaluate_danger_sensor(data, ranked, ev_list, odds_map)
        odds_move = res.get("odds_move", {"has_prev": False, "drops": [], "rises": [], "diff_map": {}})
        diff_map = odds_move.get("diff_map", {})
        raw_by_boat = {b["boat"]: b for b in data["boats"]}
        race_key = f"{res['date_str']}_{res['place']}_{res['race']}"
        orig_data = boat_ai.normalize_orig_exhibit(
            res.get("orig_exhibit") or st.session_state["orig_exhibit_store"].get(race_key, {})
        )

        marks_order = ["◎", "○", "▲", "△", "☆", ""]
        boat_to_mark = {r["boat"]: marks_order[min(i, 5)] for i, r in enumerate(ranked)}
        ranked_by_boat = {r["boat"]: (i + 1, r) for i, r in enumerate(ranked)}

        profile = boat_ai.PLACE_PROFILES.get(res["place"], {})
        chips = []
        if data.get("deadline"):
            chips.append(f'<span class="info-chip">🕒 締切 {data["deadline"]}</span>')
        if profile.get("water"):
            chips.append(f'<span class="info-chip info-chip-boost">{profile["water"]}</span>')
        if data.get("beforeinfo_updated"):
            chips.append('<span class="info-chip info-chip-ok">直前情報 反映済</span>')
        else:
            chips.append('<span class="info-chip info-chip-warn">直前未更新（出走表）</span>')
        if orig_data:
            chips.append('<span class="info-chip info-chip-ok">📸 オリジナル展示 反映済</span>')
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
            f'<div class="race-hero-date">{d_fmt} · {res.get("updated_hm", "")}更新</div>'
            f'</div>'
            f'<div class="race-hero-sub">{data.get("title", "")}</div>'
            f'<div class="chip-row">{"".join(chips)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # 📸 オリジナル展示スクショ解析パネル（1枚選ぶだけで一発自動反映！）
        if orig_data:
            orig_tags = boat_ai.evaluate_orig_exhibit_tags(orig_data)
            tr_html = []
            for b_no in range(1, 7):
                rb = raw_by_boat.get(b_no, {})
                ot = orig_tags.get(b_no, {})
                vi = f"{ot['isshu']:.2f}" if ot.get("isshu") is not None else "-"
                vm = f"{ot['mawari']:.2f}" if ot.get("mawari") is not None else "-"
                vc = f"{ot['chokusen']:.2f}" if ot.get("chokusen") is not None else "-"

                ci = ' class="orig-best"' if ot.get("is_best_isshu") else ""
                cm = ' class="orig-best"' if ot.get("is_best_mawari") else ""
                cc = ' class="orig-best"' if ot.get("is_best_chokusen") else ""

                lbl = ot.get("label", "普通")
                ev_html = (
                    f'<span class="orig-eval-plain">{lbl}</span>'
                    if lbl in ("普通", "やや劣勢", "")
                    else f'<span class="orig-eval-pill">{lbl}</span>'
                )
                short_name = (rb.get("name") or "").split()[0] if rb.get("name") else f"{b_no}号艇"
                tr_html.append(
                    f'<tr>'
                    f'<td style="display:flex;align-items:center;gap:5px;">{boat_badge(b_no, True)}<span style="white-space:nowrap;">{short_name}</span></td>'
                    f'<td{ci}>{vi}</td><td{cm}>{vm}</td><td{cc}>{vc}</td><td>{ev_html}</td>'
                    f'</tr>'
                )

            st.markdown(
                f'<div class="orig-card">'
                f'<div class="orig-head">'
                f'<span class="orig-title">📸 オリジナル展示スクショ解析</span>'
                f'<span class="orig-done">✓ スコア反映済</span>'
                f'</div>'
                f'<table class="orig-table">'
                f'<thead><tr><th>艇 / 選手</th><th>1周</th><th>回り足</th><th>直線</th><th>評価</th></tr></thead>'
                f'<tbody>{"".join(tr_html)}</tbody>'
                f'</table>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with st.expander(
            "📸 オリジナル展示スクショ（1枚選ぶだけで自動反映）" + (" ✓反映済" if orig_data else ""),
            expanded=False,
        ):
            st.caption("「オリジナル展示」の表を1枚選ぶだけで、ボタンを押さずに自動で読み取って計算します。")
            up_ver = st.session_state.get(f"orig_up_ver_{race_key}", 0)
            orig_img = st.file_uploader(
                "オリジナル展示のスクショを1枚選択",
                type=["png", "jpg", "jpeg", "webp"],
                accept_multiple_files=False,
                key=f"orig_up_{race_key}_{up_ver}",
                label_visibility="collapsed",
            )

            if orig_img is not None:
                img_bytes = orig_img.getvalue()
                img_mime = orig_img.type or "image/png"
                img_sig = f"{race_key}_{hashlib.md5(img_bytes).hexdigest()}"

                if st.session_state.get("last_parsed_img_sig") != img_sig:
                    with st.spinner("📸 スクショを自動で読み取り中（軽量化＆解析）..."):
                        ext = gemini_analyst.extract_orig_exhibit_from_image(img_bytes, img_mime)
                    st.session_state["last_parsed_img_sig"] = img_sig
                    if ext["ok"]:
                        st.session_state["orig_exhibit_store"][race_key] = ext["data"]
                        st.session_state.pop("last_img_error", None)
                        recompute_result_with_orig(res, ext["data"], ai_weights)
                        res["ai_report"] = ""
                        st.toast("📸 オリジナル展示を反映しました！")
                        st.rerun()
                    else:
                        st.session_state["last_img_error"] = ext["error"]

            if st.session_state.get("last_img_error") and orig_img is not None:
                st.error(f"うまく読めませんでした：{st.session_state['last_img_error']}")

            oc1, oc2 = st.columns([2, 1])
            with oc1:
                if st.button(
                    "🔄 この写真をもう1回読み取る",
                    use_container_width=True,
                    disabled=(orig_img is None),
                    key=f"btn_retry_orig_{race_key}",
                ):
                    st.session_state["last_parsed_img_sig"] = ""
                    st.session_state.pop("last_img_error", None)
                    st.rerun()
            with oc2:
                if st.button(
                    "解除",
                    use_container_width=True,
                    disabled=(not bool(orig_data) and orig_img is None),
                    key=f"btn_clear_orig_{race_key}",
                ):
                    st.session_state["orig_exhibit_store"].pop(race_key, None)
                    st.session_state["last_parsed_img_sig"] = ""
                    st.session_state.pop("last_img_error", None)
                    st.session_state[f"orig_up_ver_{race_key}"] = up_ver + 1
                    recompute_result_with_orig(res, {}, ai_weights)
                    res["ai_report"] = ""
                    st.rerun()

            if orig_data:
                with st.popover("✏️ 数字にズレがあれば手動で直す"):
                    edited = {}
                    for b_no in range(1, 7):
                        cur = orig_data.get(b_no, {})
                        ec1, ec2, ec3, ec4 = st.columns([1, 2, 2, 2])
                        with ec1:
                            st.markdown(f"**{b_no}号艇**")
                        with ec2:
                            vi_s = st.text_input(
                                "1周", value="" if cur.get("isshu") is None else f"{cur['isshu']:.2f}",
                                key=f"ed_i_{race_key}_{b_no}", label_visibility="collapsed", placeholder="1周"
                            )
                        with ec3:
                            vm_s = st.text_input(
                                "回り足", value="" if cur.get("mawari") is None else f"{cur['mawari']:.2f}",
                                key=f"ed_m_{race_key}_{b_no}", label_visibility="collapsed", placeholder="回り足"
                            )
                        with ec4:
                            vc_s = st.text_input(
                                "直線", value="" if cur.get("chokusen") is None else f"{cur['chokusen']:.2f}",
                                key=f"ed_c_{race_key}_{b_no}", label_visibility="collapsed", placeholder="直線"
                            )
                        edited[b_no] = {
                            "isshu": boat_ai.parse_float(vi_s),
                            "mawari": boat_ai.parse_float(vm_s),
                            "chokusen": boat_ai.parse_float(vc_s),
                        }
                    if st.button("✅ 修正した数字で再計算する", type="primary", use_container_width=True, key=f"btn_apply_ed_{race_key}"):
                        clean_ed = boat_ai.normalize_orig_exhibit(edited)
                        st.session_state["orig_exhibit_store"][race_key] = clean_ed
                        recompute_result_with_orig(res, clean_ed, ai_weights)
                        res["ai_report"] = ""
                        st.rerun()

        # 🛑 絶対見送りセンサー
        d_reasons_html = ""
        if danger.get("reasons"):
            d_reasons_html = '<div class="danger-reasons">' + " ／ ".join(f"・{r}" for r in danger["reasons"]) + "</div>"
        st.markdown(
            f'<div class="danger-banner {danger["cls"]}">'
            f'<div class="danger-title">{danger["title"]}</div>'
            f'<div class="danger-desc">{danger["desc"]}</div>'
            f'{d_reasons_html}'
            f'</div>',
            unsafe_allow_html=True,
        )

        # 自信度＆結論カード
        conf = compute_confidence(ranked, ev_list, odds_map, danger)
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
        if danger["level"] == "RED":
            kanpe_txt = "🛑 見送り（ケン）推奨"
        elif ev_list:
            pick_combos = [c for c, _, _, _ in ev_list[:4]]
            kanpe_txt = " ／ ".join(format_formation_lines(pick_combos))
        elif odds_map:
            kanpe_txt = "お宝なし → 見送り推奨"
        else:
            pick_combos = [c for c, _ in top_prob[:4]]
            kanpe_txt = " ／ ".join(format_formation_lines(pick_combos))

        # ⑦イメージ完全再現：AI推奨レース（2×3 6艇カラーグリッド ＋ 3連単フォーカス）
        pill_extra = (
            " lux-conf-pill-red" if danger["level"] == "RED"
            else (" lux-conf-pill-skip" if conf["cls"] == "conf-skip" else "")
        )
        grid6_html = []
        for b_no in range(1, 7):
            rb_info = ranked_by_boat.get(b_no)
            if rb_info:
                _, r_obj = rb_info
                s_nm = (r_obj["name"] or "").split()[0][:5]
                s_pct = f'{r_obj["win_prob"]*100:.0f}%'
            else:
                s_nm, s_pct = f"{b_no}号艇", "-"
            grid6_html.append(
                f'<div class="lux-6cell">{boat_badge(b_no, True)}'
                f'<div style="min-width:0;"><div class="lux-6name">{s_nm}</div>'
                f'<div class="lux-6pct">{s_pct}</div></div></div>'
            )

        role_labels = ["本命", "対抗", "穴推奨", "押さえ"]
        focus_rows_html = []
        if danger["level"] == "RED":
            focus_rows_html.append(
                '<div style="font-size:12.5px;font-weight:800;color:#B91C1C;padding:4px 0;">🛑 絶対見送りセンサー発動のためケン推奨</div>'
            )
        elif ev_list:
            for fi, (fc, fp, fo, fev) in enumerate(ev_list[:4]):
                rl = role_labels[min(fi, 3)]
                focus_rows_html.append(
                    f'<div class="lux-focus-row">'
                    f'{combo_html(fc[0], fc[1], fc[2])}'
                    f'<div><span class="lux-focus-odd">{fo:.1f}倍</span>'
                    f'<span class="lux-focus-role">({rl} · EV{fev:.2f})</span></div>'
                    f'</div>'
                )
        else:
            for fi, (fc, fp) in enumerate(top_prob[:4]):
                rl = role_labels[min(fi, 3)]
                odd_v = odds_map.get(fc)
                odd_s = f"{odd_v:.1f}倍" if odd_v else f"{fp*100:.1f}%"
                focus_rows_html.append(
                    f'<div class="lux-focus-row">'
                    f'{combo_html(fc[0], fc[1], fc[2])}'
                    f'<div><span class="lux-focus-odd">{odd_s}</span>'
                    f'<span class="lux-focus-role">({rl})</span></div>'
                    f'</div>'
                )

        st.markdown(
            f'<div class="lux-race-card">'
            f'<div class="lux-race-top">'
            f'<div><div class="lux-race-title">AI推奨レース · {res["place"]} {res["race"]}R</div>'
            f'<div class="lux-race-sub">{conf["reason"]}</div></div>'
            f'<span class="lux-conf-pill{pill_extra}">{conf["grade"]}</span>'
            f'</div>'
            f'<div class="lux-6grid">{"".join(grid6_html)}</div>'
            f'<div class="lux-focus-box">'
            f'<div class="lux-focus-head">'
            f'<span class="lux-focus-title">AI推奨 3連単 フォーカス</span>'
            f'<span class="lux-focus-tag">3連単</span>'
            f'</div>'
            f'{"".join(focus_rows_html)}'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # 📡 直前オッズ＆展示だけ高速再チェック
        rc_btn1, rc_btn2 = st.columns([3, 1])
        with rc_btn1:
            fast_recheck = st.button(
                "🔄 直前オッズ＆展示を高速再チェック（急売れ検知）",
                use_container_width=True, key="btn_fast_recheck",
            )
        with rc_btn2:
            reset_snap = st.button(
                "基準更新", use_container_width=True, key="btn_reset_snap",
            )

        if reset_snap and odds_map:
            st.session_state["odds_snapshots"][race_key] = {
                "time": datetime.datetime.now(JST).strftime("%H:%M"),
                "odds": dict(odds_map),
            }
            res["odds_move"] = {"has_prev": False, "prev_time": datetime.datetime.now(JST).strftime("%H:%M"), "curr_time": datetime.datetime.now(JST).strftime("%H:%M"), "drops": [], "rises": [], "diff_map": {}}
            st.toast("今のオッズを基準にセットしました！")
            st.rerun()

        if fast_recheck:
            jcd = boat_ai.PLACES[res["place"]]
            pt_rc = ProgressTracker("最新の直前情報・展示を取得中...")
            new_data = copy.deepcopy(res["data"])
            pt_rc.update(25, "最新の直前情報・展示を取得中...")
            try:
                before = boat_ai.parse_beforeinfo(res["date_str"], jcd, res["race"], retries=2, timeout=(8, 20))
                new_data["weather"] = before["weather"]
                new_data["beforeinfo_updated"] = before["updated"]
                for b in new_data["boats"]:
                    num = b["boat"]
                    if num in before["exhibit"]:
                        b.update(before["exhibit"][num])
                    if num in before["start_display"]:
                        b.update(before["start_display"][num])
            except Exception:
                pass
            pt_rc.update(62, "最新の3連単オッズを取得中...")
            new_odds = boat_ai.fetch_trifecta_odds(res["date_str"], jcd, res["race"], retries=2, timeout=(8, 20))
            pt_rc.update(86, "急売れ検知＆期待値を再計算中...")
            res["data"] = new_data
            res["odds_map"] = new_odds
            res["updated_hm"] = datetime.datetime.now(JST).strftime("%H:%M")
            recompute_result_with_orig(res, orig_data, ai_weights)
            res["odds_move"] = analyze_odds_movement(race_key, new_odds)
            _save_predict_cache(race_key, res)
            pt_rc.done("最新オッズ＆展示に更新しました！")
            st.rerun()

        if odds_move.get("has_prev"):
            drops = odds_move.get("drops", [])
            if drops:
                rows_html = []
                for d in drops[:4]:
                    c = d["comb"]
                    rows_html.append(
                        f'<div class="radar-item">'
                        f'{combo_html(c[0], c[1], c[2])}'
                        f'<span><b>{d["old"]:.1f}倍 → {d["new"]:.1f}倍</b>'
                        f'<span class="drop-badge">🔥 急売れ {d["pct"]:.0f}%</span></span>'
                        f'</div>'
                    )
                st.markdown(
                    f'<div class="radar-box">'
                    f'<div class="radar-title">📡 直前オッズ急落レーダー（{odds_move["prev_time"]} → {odds_move["curr_time"]}）</div>'
                    f'{"".join(rows_html)}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.caption(f"📡 オッズ急落レーダー（{odds_move['prev_time']} → {odds_move['curr_time']}）：今のところ大きな急売れ（-12%以上）はありません。")
        elif odds_map:
            st.caption(f"📡 オッズ基準を記録済（{odds_move.get('prev_time', '')}）。締切3分前に上の「高速再チェック」を押すと急売れが光ります。")

        if notes:
            note_lines = "<br>".join(f"・{n}" for n in notes)
            st.markdown(f'<div class="note-box">{note_lines}</div>', unsafe_allow_html=True)

        tab_card, tab_bet, tab_ai = st.tabs(["🚤 出走表・印", "💰 買い目・配分", "🤖 AI展開"])

        with tab_card:
            sort_mode = pick_chips(
                "並び順", ["枠番順（出走表）", "AI強い順"], "枠番順（出走表）", key="sort_card_mode",
            )
            max_prob = max((r["win_prob"] for r in ranked), default=0.5)
            display_list = (
                [ranked_by_boat[b_no] for b_no in range(1, 7) if b_no in ranked_by_boat]
                if sort_mode == "枠番順（出走表）"
                else [(i + 1, r) for i, r in enumerate(ranked)]
            )

            for rank_i, r in display_list:
                raw = raw_by_boat.get(r["boat"], {})
                mark = boat_to_mark.get(r["boat"], "")
                ex_s = f"{r['ex_time']:.2f}" if r["ex_time"] is not None else "-"
                st_ex = raw.get("st_exhibit") or "-"
                f_txt = raw.get("F", "-")
                wt = r.get("weight")
                wt_html = f'<span class="wt-kg">{wt:.1f}kg</span>' if wt is not None else ""
                orig_lbl = r.get("orig_label", "")
                orig_badge = (
                    f' <span class="orig-eval-pill">{orig_lbl}</span>'
                    if orig_lbl and orig_lbl not in ("普通", "やや劣勢") else ""
                )
                pct = r["win_prob"] * 100
                bar_w = min(100, int(r["win_prob"] / max(max_prob, 0.01) * 100))

                local_badge = ' <span class="class-tag" style="background:#DBEAFE;color:#1D4ED8;border-color:#93C5FD;">🏠地元</span>' if r.get("is_local") else ""
                s_res = r.get("series_results") or raw.get("series_results") or []
                series_badge = (
                    f' <span class="class-tag" style="background:#FEF3C7;color:#92400E;border-color:#FCD34D;">今節{"-".join(str(x) for x in s_res[-4:])}</span>'
                    if s_res else ""
                )
                card_cls = "wt-racer wt-racer-honmei" if mark == "◎" else "wt-racer"
                c_cls = "class-tag class-a1" if r["class"] == "A1" else "class-tag"
                boost_html = '<span class="boost-dot">★注目</span>' if r["boaters_boost"] > 0 else ""

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="wt-racer-top">'
                    f'<div class="wt-racer-left">'
                    f'{boat_badge(r["boat"])}{mark_badge(mark)}'
                    f'<div style="min-width:0;">'
                    f'<span class="racer-name">{r["name"]}</span>'
                    f'<span class="{c_cls}">{r["class"]}</span>{local_badge}{series_badge}{wt_html}{boost_html}{orig_badge}'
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

        with tab_bet:
            sel_info = res.get("sel") or {}
            sel_rec_combos = sel_info.get("recommended_combos") or []
            sel_pick_mode = sel_info.get("pick_mode") or "厳選推奨"
            prob_by_combo = {c: p for c, p in top_prob}
            if odds_map:
                st.markdown(
                    '<div class="sec-label"><span>💴 自動・資金配分（トリガミ防止）</span><span class="sec-sub">予算を選ぶだけ</span></div>',
                    unsafe_allow_html=True,
                )
                budget_choice = pick_chips(
                    "予算", [500, 1000, 2000, 3000, 5000, 10000],
                    st.session_state["budget_yen"], key="chips_budget", fmt_fn=lambda y: f"¥{y:,}",
                )
                st.session_state["budget_yen"] = budget_choice

                target_options = []
                sel_opt_lbl = None
                if sel_rec_combos:
                    sel_opt_lbl = f"🏆 厳選TOP10推奨（{len(sel_rec_combos)}点・{sel_pick_mode}）"
                    target_options.append(sel_opt_lbl)
                target_options.extend(["💎 お宝厳選（最大4点）", "🎯 的中重視（上位6点）"])
                if sel_opt_lbl and res.get("from_selection"):
                    default_idx = 0
                elif ev_list:
                    default_idx = target_options.index("💎 お宝厳選（最大4点）")
                else:
                    default_idx = target_options.index("🎯 的中重視（上位6点）")

                ac1, ac2 = st.columns(2)
                with ac1:
                    alloc_target = st.selectbox(
                        "配分する買い目", target_options,
                        index=default_idx,
                        key=f"alloc_target_sel_{race_key}_{1 if res.get('from_selection') else 0}",
                    )
                with ac2:
                    alloc_mode_label = st.selectbox(
                        "お金の分け方", ["トリガミ防止（均等払戻）", "ぜんぶ同じ金額（均等買い）"], key="alloc_mode_sel",
                    )
                alloc_mode = "even_return" if "トリガミ" in alloc_mode_label else "even_stake"

                if alloc_target.startswith("🏆"):
                    target_items = []
                    for c in sel_rec_combos:
                        det = detail_map.get(c, {})
                        odd = odds_map.get(c)
                        prob = det.get("prob", prob_by_combo.get(c, 0.0))
                        target_items.append({
                            "comb": c, "prob": prob, "odd": odd,
                            "ev": (prob * odd) if odd else 0.0,
                            "detail": det,
                        })
                elif alloc_target.startswith("💎"):
                    target_items = [
                        {"comb": c, "prob": p, "odd": o, "ev": e, "detail": detail_map.get(c, {})}
                        for c, p, o, e in ev_list[:4]
                    ]
                else:
                    target_items = [
                        {
                            "comb": c, "prob": p, "odd": odds_map.get(c),
                            "ev": (p * odds_map[c]) if odds_map.get(c) else 0.0,
                            "detail": detail_map.get(c, {}),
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

                    f_lines = format_formation_lines([r["comb"] for r in alloc["rows"]])
                    st.markdown(
                        f'<div class="kanpe-box">'
                        f'<span style="font-size:11px;color:#8C651B;font-weight:900;">📝 テレボート投票カンペ（{len(alloc["rows"])}点）</span><br>'
                        f'<b>{" ／ ".join(f_lines)}</b>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                    for row in alloc["rows"]:
                        b1, b2, b3 = row["comb"]
                        det = row.get("detail", {})
                        m_prob = det.get("market_prob", 0.0)
                        v_ratio = det.get("value_ratio", 1.0)
                        edge_pct = (row["prob"] - m_prob) * 100
                        tag = det.get("tag", "")
                        mv = diff_map.get(row["comb"], {})

                        if row["ev"] >= 1.1:
                            card_cls, badge_cls = "bet-card bet-card-ev", "ev-badge ev-high"
                        elif tag == "売れすぎ注意":
                            card_cls, badge_cls = "bet-card bet-card-trap", "ev-badge ev-trap"
                        else:
                            card_cls, badge_cls = "bet-card", "ev-badge ev-mid"

                        extra_tags = []
                        if row["ev"] >= 1.1 and edge_pct > 0:
                            extra_tags.append(f'<span class="dist-tag">割安 {v_ratio:.2f}倍 (+{edge_pct:.1f}%)</span>')
                        if mv.get("tag") == "drop":
                            extra_tags.append(f'<span class="drop-badge">🔥 急売れ {mv["pct"]:.0f}%</span>')
                        elif mv.get("tag") == "rise":
                            extra_tags.append(f'<span class="rise-badge">📈 +{mv["pct"]:.0f}%</span>')
                        tags_html = f'<div style="margin-top:3px;">{"".join(extra_tags)}</div>' if extra_tags else ""

                        pay_cls = "payout-ng" if row["is_torigami"] else "payout-ok"
                        tg_txt = " ⚠️トリガミ" if row["is_torigami"] else ""

                        st.markdown(
                            f'<div class="{card_cls}">'
                            f'<div class="bet-row-main">'
                            f'<div>{combo_html(b1, b2, b3)}{tags_html}</div>'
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

                    st.link_button("🚤 公式サイト（テレボート）へ移動する", "https://www.boatrace.jp/", use_container_width=True)

                if traps:
                    st.markdown(
                        '<div class="sec-label"><span>⚠️ 売れすぎ注意（買わない方がいい罠）</span><span class="sec-sub">オッズ安すぎ</span></div>',
                        unsafe_allow_html=True,
                    )
                    for t in traps:
                        b1, b2, b3 = t["comb"]
                        st.markdown(
                            f'<div class="bet-card bet-card-trap"><div class="bet-row-main">'
                            f'{combo_html(b1, b2, b3)}'
                            f'<div style="text-align:right;">'
                            f'<span class="bet-odds">{t["odd"]:.1f}倍</span>'
                            f'<span class="ev-badge ev-trap">EV {t["ev"]:.2f}</span>'
                            f'<div class="bet-prob">市場 {t["market_prob"]*100:.1f}% vs AI {t["prob"]*100:.1f}%</div>'
                            f'</div></div></div>',
                            unsafe_allow_html=True,
                        )
            else:
                if sel_rec_combos:
                    st.markdown(
                        f'<div class="empty-box">オッズ未発売のため、自動・資金配分はオッズ公開後に使えます。<br>下に <b>🏆 厳選TOP10推奨（{len(sel_rec_combos)}点・{sel_pick_mode}）</b> を表示しています。</div>',
                        unsafe_allow_html=True,
                    )
                    for (b1, b2, b3) in sel_rec_combos:
                        prob = detail_map.get((b1, b2, b3), {}).get("prob", prob_by_combo.get((b1, b2, b3), 0.0))
                        st.markdown(
                            f'<div class="bet-card"><div class="bet-row-main">'
                            f'{combo_html(b1, b2, b3)}'
                            f'<div class="bet-prob">AI確率 <b>{prob*100:.2f}%</b></div>'
                            f'</div></div>',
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

        with tab_ai:
            ai_sub = "オリジナル展示反映版" if orig_data else "水質・体重・壁の厚さ反映"
            st.markdown(
                f'<div class="sec-label"><span>🤖 Gemini 展開＆勝負度レポート</span><span class="sec-sub">{ai_sub}</span></div>',
                unsafe_allow_html=True,
            )
            if res.get("ai_report"):
                st.markdown(res["ai_report"])
            else:
                msg = (
                    "オリジナル展示を反映した最新データで、Gemini展開推理を実行できます！"
                    if orig_data else
                    "このレースはまだGemini展開推理を実行していません。下のボタンから1タップで推理できます。"
                )
                st.markdown(f'<div class="empty-box">{msg}</div>', unsafe_allow_html=True)
                if st.button("🤖 最新データでGemini展開推理を実行する", type="primary", use_container_width=True, key="btn_run_ai_ondemand"):
                    pt_ai = ProgressTracker("最新データを整理中...")
                    pt_ai.update(25, "最新データを整理中...")
                    prompt = gemini_analyst.build_prompt(
                        data, ranked, notes, top_prob, ev_list, odds_map, res["boaters"], distortion, ai_weights, orig_data
                    )
                    pt_ai.update(65, "Gemini AI が足色・展開・勝負度を推理中...")
                    res["ai_report"] = gemini_analyst.ask_gemini(prompt)
                    res["use_ai"] = True
                    _save_predict_cache(race_key, res)
                    pt_ai.done("展開推理が完了しました！")
                    st.rerun()

        # ◀ 前のR / 次のR ▶ ワンタップ移動バー（下にスクロールしたまま即移動）
        def _step_race(delta: int):
            nxt = max(1, min(12, int(st.session_state["race_no"]) + delta))
            st.session_state["race_no"] = nxt
            st.session_state.pop("chips_race_no", None)

        st.markdown('<div style="height:8px;"></div>', unsafe_allow_html=True)
        q1, q2, q3 = st.columns([1, 1, 1.2])
        with q1:
            st.button(
                f"◀ {max(1, res['race'] - 1)}Rへ",
                on_click=_step_race, args=(-1,),
                disabled=(res["race"] <= 1),
                use_container_width=True, key="btn_quick_prev_r",
            )
        with q2:
            st.button(
                f"{min(12, res['race'] + 1)}Rへ ▶",
                on_click=_step_race, args=(1,),
                disabled=(res["race"] >= 12),
                use_container_width=True, key="btn_quick_next_r",
            )
        with q3:
            st.button(
                "🔍 お宝一覧へ",
                on_click=set_mode, args=("scanner",),
                use_container_width=True, key="btn_quick_to_scan",
            )


# ============================================================
# モード1.5：🏆 厳選TOP10 ＆ 会場別・厳選（最大5R・毎日自動学習連動）
# ============================================================
elif active_mode == "top10":
    top10_date = st.session_state.get("top10_date", today_jst)
    top10_date_str = top10_date.strftime("%Y%m%d")
    w_sig_top = f"{ai_weights.get('trained_races', 0)}_{ai_weights.get('last_updated', '')}"
    sel_profile = load_selection_profile_cached(w_sig_top)
    sel_trained = sel_profile.get("trained_races", 0)
    sel_ntg = sel_profile.get("global_non_torigami_rate", 0.0)
    sel_roi = sel_profile.get("global_top6_roi", 0.0)
    sel_upd = sel_profile.get("updated_at") or "初回学習前（基本ルール稼働）"

    st.markdown(
        f'<div class="lux-card">'
        f'<div class="lux-card-head">'
        f'<div><div class="lux-head-title">今日の厳選TOP10 ＆ 会場別厳選</div>'
        f'<div class="lux-head-sub">DAILY SELF-LEARNING SELECTION ENGINE</div></div>'
        f'<div class="lux-head-ico">🏆</div>'
        f'</div>'
        f'<div class="lux-card-body">'
        f'<div class="chip-row" style="margin-top:0;">'
        f'<span class="info-chip info-chip-ok">🧠 学習済 {sel_trained}R</span>'
        f'<span class="info-chip info-chip-boost">ガミり回避6点基準</span>'
        f'<span class="info-chip">毎日23:15 最強更新</span>'
        f'</div>'
        f'<div style="font-size:11.5px;color:#5C564D;font-weight:700;margin-top:8px;line-height:1.55;">'
        + (
            f'直近学習実績：非ガミり的中率 <b>{sel_ntg:.1f}%</b> ／ 6点回収率 <b>{sel_roi:.1f}%</b>（更新: {sel_upd}）'
            if sel_trained > 0 else
            '毎晩の自動学習ロボットが全場データを解析し、会場相性・2コース差し頭・ガミり回避精度を毎日自動でアップデートします。'
        )
        + '</div></div></div>',
        unsafe_allow_html=True,
    )

    with st.expander("別の日付に変更する", expanded=False):
        new_t10_date = st.date_input("開催日", value=top10_date, key="top10_date")
        top10_date_str = new_t10_date.strftime("%Y%m%d")

    def _jump_from_selection(item_obj: dict):
        st.session_state["selected_place"] = item_obj["place"]
        st.session_state["race_no"] = item_obj["race"]
        st.session_state.pop(f"chips_pred_{item_obj['date_str']}", None)
        st.session_state.pop("chips_race_no", None)
        r_key = f"{item_obj['date_str']}_{item_obj['place']}_{item_obj['race']}"
        prev = _get_predict_cache(r_key) or {}
        jumped = {
            "place": item_obj["place"], "race": item_obj["race"],
            "date_str": item_obj["date_str"], "data": item_obj["data"],
            "ranked": item_obj["ranked"], "notes": item_obj["notes"],
            "top_prob": item_obj["top_prob"], "ev_list": item_obj["ev_list"],
            "distortion": item_obj["distortion"], "danger": item_obj["danger"],
            "odds_move": item_obj["odds_move"], "odds_map": item_obj["odds_map"],
            "sel": item_obj.get("sel"),
            "from_selection": True,
            "orig_exhibit": prev.get("orig_exhibit") or item_obj.get("orig_exhibit", {}),
            "boaters": prev.get("boaters", []),
            "use_ai": prev.get("use_ai", False),
            "ai_report": prev.get("ai_report", ""),
            "updated_hm": prev.get("updated_hm") or datetime.datetime.now(JST).strftime("%H:%M"),
        }
        st.session_state["last_result"] = jumped
        _save_predict_cache(r_key, jumped)
        st.session_state["active_mode"] = "predict"
        st.session_state["nav_mode_pills"] = MODE_TO_LABEL["predict"]

    def _render_selection_card(idx_rank: int, it: dict, key_prefix: str):
        sel = it["sel"]
        danger = it["danger"]
        tier = sel["tier"]
        tier_cls = "conf-s" if tier == "S" else ("conf-a" if tier == "A" else "conf-b")
        card_cls = "scan-card scan-card-hot" if tier in ("S", "A") else "scan-card"

        top1 = it["ranked"][0] if it["ranked"] else None
        honmei_s = f"◎ {top1['boat']}号艇 {top1['name']}（{top1['win_prob']*100:.0f}%）" if top1 else ""

        dl = (it.get("data") or {}).get("deadline", "")
        dl_badge = f'<span class="info-chip">🕒 締切 {dl}</span>' if dl else ""

        tg_st = sel["torigami_status"]
        pick_mode = sel.get("pick_mode") or ("4点鉄板枠" if tg_st == "OK_4PT" else "6点バランス枠")
        is_4pt = (tg_st == "OK_4PT" or pick_mode == "4点鉄板枠")
        mode_badge = (
            '<span class="info-chip info-chip-ok">🎯 4点鉄板枠</span>'
            if is_4pt else '<span class="info-chip">⚖️ 6点バランス枠</span>'
        )
        if tg_st == "OK_4PT":
            tg_badge = '<span class="info-chip info-chip-ok">4点ガミりなし◎</span>'
        elif tg_st == "OK":
            tg_badge = '<span class="info-chip info-chip-ok">6点ガミりなし◎</span>'
        elif tg_st == "CAUTION":
            tg_badge = '<span class="info-chip info-chip-warn">安目1〜2点注意</span>'
        else:
            tg_badge = '<span class="info-chip">オッズ発売前</span>'
        pre_gami_badge = (
            '<span class="info-chip info-chip-warn">⚠️ 堅め・直前ガミ注意</span>'
            if (tg_st == "PRE_ODDS" and top1 and top1.get("win_prob", 0.0) >= 0.55)
            else ""
        )
        stab_badge = '<span class="info-chip info-chip-warn">⚠️ 安定板</span>' if sel.get("is_stabilizer") else ""

        reason_chips = "".join(
            f'<span class="info-chip info-chip-boost">{r_txt}</span>'
            for r_txt in sel.get("reasons", [])
        )
        rec_combos = sel.get("recommended_combos") or sel.get("top6_combos") or [c for c, _ in it["top_prob"][:6]]
        pt_cnt = len(rec_combos) if rec_combos else (4 if is_4pt else 6)
        form_txt = " ／ ".join(format_formation_lines(rec_combos)) if rec_combos else "-"
        odds_sub = (
            f"{pt_cnt}点最低 {sel['est_min_odds']:.1f}倍 · 平均 {sel['est_avg_odds']:.1f}倍"
            if sel.get("est_min_odds") is not None else "オッズ公開後に自動判定"
        )

        st.markdown(
            f'<div class="{card_cls}">'
            f'<div class="scan-head">'
            f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
            f'<span style="font-size:17px;font-weight:900;color:#141519;">#{idx_rank} {it["place"]} {it["race"]}R</span>'
            f'<span class="conf-badge {tier_cls}">厳選 {tier} · {sel["selection_score"]:.0f}pt</span>'
            f'</div>'
            f'<span style="font-size:11.5px;font-weight:800;color:#5C564D;">{danger["icon"]}</span>'
            f'</div>'
            f'<div class="chip-row" style="margin:4px 0 7px 0;">{dl_badge}{mode_badge}{tg_badge}{pre_gami_badge}{stab_badge}{reason_chips}</div>'
            f'<div class="scan-meta">'
            f'{honmei_s} ／ {pt_cnt}点カバー率 <b>{sel["top6_prob"]:.1f}%</b><br>'
            f'推奨{pt_cnt}点：<b>{form_txt}</b><br>'
            f'<span style="font-size:11.5px;color:#7A7265;">{odds_sub}</span>'
            f'</div></div>',
            unsafe_allow_html=True,
        )
        st.button(
            f"🎯 {it['place']} {it['race']}R の詳細・資金配分を開く",
            key=f"{key_prefix}_{it['place']}_{it['race']}_{idx_rank}",
            on_click=_jump_from_selection, args=(it,), use_container_width=True,
        )

    inc_fin_t10 = st.toggle(
        "終了済みレースも含める（振り返り用）",
        value=False, key="tog_top10_include_finished",
    )

    tab_t10, tab_v5 = st.tabs(["🏆 今日の厳選TOP10（全場）", "🏟 会場別・厳選（最大5R）"])

    with tab_t10:
        place_info_t10 = fetch_active_places_info(top10_date_str)
        live_places_t10 = place_info_t10.get("active", [])
        canceled_t10 = place_info_t10.get("canceled", [])
        if canceled_t10:
            st.caption(f"🛡️ 本日中止・順延（自動除外済）：{'・'.join(canceled_t10)}")

        check_live_t10 = st.toggle(
            "💎 上位候補の最新オッズ＆ガミり最終チェックまで行う（おすすめ）",
            value=True, key="tog_top10_live_odds",
        )
        t10_store = get_shared_cache()["top10_all"]
        t10_cache_key = f"{top10_date_str}_{'all' if inc_fin_t10 else 'open'}"
        cached_t10 = t10_store.get(t10_cache_key)
        t10_btn_lbl = (
            f"🔄 今日の厳選TOP10を最新データで再選別する（全{len(live_places_t10)}場）"
            if cached_t10 else
            f"🏆 今日の厳選TOP10を自動選別する（全{len(live_places_t10)}場横断）"
        )
        run_t10 = st.button(
            t10_btn_lbl,
            type="secondary" if cached_t10 else "primary",
            use_container_width=True,
            disabled=(len(live_places_t10) == 0),
            key="btn_run_top10_all",
        )
        if not live_places_t10:
            st.info("本日の開催場一覧を取得できませんでした。少し時間をおいて再度お試しください。")

        if run_t10 and live_places_t10:
            res_t10 = run_top10_all_scan(
                top10_date_str, live_places_t10, ai_weights, sel_profile,
                check_live_odds=check_live_t10,
                include_finished=inc_fin_t10,
            )
            t10_store[t10_cache_key] = res_t10
            cached_t10 = res_t10

        if not cached_t10:
            st.markdown(
                '<div class="guide-card">'
                '<div class="guide-title">🏆 今日の厳選TOP10（無理な数合わせなし）</div>'
                '<div class="guide-step"><b>1.</b> 本日開催の全会場を横断チェックし、赤信号・B級運ゲー・6点ガミり地雷を自動除外</div>'
                '<div class="guide-step"><b>2.</b> 硬くても6点でプラスになりやすい勝負レースや、2コース実力差し頭などを厳選スコア順に最大10R表示</div>'
                '<div class="guide-step"><b>3.</b> 基準を満たすレースが10個未満の日は、無理に水増しせず本命だけ正直に出します</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            t10_items = cached_t10.get("items", [])
            fin_sk = cached_t10.get("finished_skipped", 0)
            fin_chip = f'<span class="info-chip">終了済 {fin_sk}R 除外</span>' if fin_sk > 0 else ""
            st.markdown(
                f'<div class="race-hero">'
                f'<div class="race-hero-top">'
                f'<div class="race-hero-name">🏆 今日の厳選 {len(t10_items)}レース</div>'
                f'<div class="race-hero-date">{cached_t10.get("updated_hm", "")}更新（{cached_t10.get("elapsed", 0)}秒）</div>'
                f'</div>'
                f'<div class="chip-row">'
                f'<span class="info-chip info-chip-ok">全{cached_t10.get("scanned_places", 0)}場・{cached_t10.get("scanned_races", 0)}Rから厳選</span>'
                f'<span class="info-chip info-chip-boost">基準クリア計 {cached_t10.get("qualified_count", 0)}R</span>'
                f'{fin_chip}'
                f'</div></div>',
                unsafe_allow_html=True,
            )
            if not t10_items:
                st.markdown(
                    '<div class="empty-box">🛡️ 本日は厳選基準を満たすレースが見つかりませんでした（無理に買わず見送り推奨）。</div>',
                    unsafe_allow_html=True,
                )
            else:
                for idx_r, it in enumerate(t10_items, start=1):
                    _render_selection_card(idx_r, it, "jump_t10")

    with tab_v5:
        v5_place = render_place_selector(top10_date, "top10_selected_place", "top10", "厳選を出す会場をえらぶ")
        v5_suffix = "all" if inc_fin_t10 else "open"
        v5_key = f"{top10_date_str}_{v5_place}_{v5_suffix}"
        v5_store = get_shared_cache()["top10_venue"]
        cached_v5 = v5_store.get(v5_key)

        v5_done_places = []
        for k in v5_store.keys():
            if k.startswith(f"{top10_date_str}_") and k.endswith(f"_{v5_suffix}"):
                p_lbl = k[len(top10_date_str) + 1 : -(len(v5_suffix) + 1)]
                if p_lbl and p_lbl not in v5_done_places:
                    v5_done_places.append(p_lbl)
        if v5_done_places:
            st.caption("⚡ 選別済（タップで0秒表示）：" + "・".join(v5_done_places))

        v5_btn_lbl = (
            f"🔄 {v5_place} の厳選レースを最新オッズで再選別（読込済）"
            if cached_v5 else
            f"🏟 {v5_place} の厳選ピックアップ（最大5R）を出す"
        )
        run_v5 = st.button(
            v5_btn_lbl,
            type="secondary" if cached_v5 else "primary",
            use_container_width=True,
            key="btn_run_venue_top5",
        )
        if run_v5:
            res_v5 = run_venue_top5_scan(
                top10_date_str, v5_place, ai_weights, sel_profile,
                force_refresh=bool(cached_v5),
                include_finished=inc_fin_t10,
            )
            v5_store[v5_key] = res_v5
            _prune_cache(v5_store, 36)
            cached_v5 = res_v5

        if not cached_v5:
            st.markdown(
                '<div class="guide-card">'
                '<div class="guide-title">🏟 会場別・厳選ピックアップ（最大5R・水増しなし）</div>'
                '<div class="guide-step"><b>1.</b> 上から開催中の会場をタップしてボタンを押すだけ</div>'
                '<div class="guide-step"><b>2.</b> 全12Rを精査し、勝負になるレースだけ<b>最大5レース</b>に絞って即表示します</div>'
                '<div class="guide-step"><b>3.</b> 基準クリアが2Rだけなら2Rのみ、0Rなら「今日は見送り推奨」と正直に出します</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            v5_items = cached_v5.get("items", [])
            v5_skipped = cached_v5.get("skipped", [])
            fin_sk_v5 = cached_v5.get("finished_skipped", 0)
            fin_chip_v5 = f'<span class="info-chip">終了済 {fin_sk_v5}R 除外</span>' if fin_sk_v5 > 0 else ""
            st.markdown(
                f'<div class="race-hero">'
                f'<div class="race-hero-top">'
                f'<div class="race-hero-name">🏟 {cached_v5["place"]} 厳選 {len(v5_items)}R</div>'
                f'<div class="race-hero-date">{cached_v5.get("updated_hm", "")}更新（{cached_v5.get("elapsed", 0)}秒）</div>'
                f'</div>'
                f'<div class="chip-row">'
                f'<span class="info-chip info-chip-ok">全{cached_v5.get("total_scanned", 0)}R精査 → 厳選{len(v5_items)}R</span>'
                f'<span class="info-chip">見送り除外 {len(v5_skipped)}R</span>'
                f'{fin_chip_v5}'
                f'</div></div>',
                unsafe_allow_html=True,
            )
            if not v5_items:
                st.markdown(
                    f'<div class="empty-box">🛡️ 本日の <b>{cached_v5["place"]}</b> は厳選基準を満たすレースがありませんでした（今日は見送り推奨）。<br>'
                    '無理に数合わせをせず、他の会場か「今日の厳選TOP10」から狙うのがおすすめです。</div>',
                    unsafe_allow_html=True,
                )
            else:
                for idx_r, it in enumerate(v5_items, start=1):
                    _render_selection_card(idx_r, it, "jump_v5")

            if v5_skipped:
                with st.expander(f"🛡️ 除外した見送りレース一覧（{len(v5_skipped)}R）", expanded=False):
                    for sk in v5_skipped:
                        st.caption(f"・{sk['race']}R：{sk['sel'].get('skip_reason', '基準未満')}（スコア {sk['sel']['selection_score']:.0f}pt）")


# ============================================================
# モード2：🔍 お宝レース自動スキャナー（＋noteパック＆Xワンタップ連携）
# ============================================================
elif active_mode == "scanner":
    scan_date = st.session_state.get("scan_date", today_jst)
    scan_place = render_place_selector(scan_date, "scan_selected_place", "scan", "① お宝を探すレース場")
    scan_date_str = scan_date.strftime("%Y%m%d")

    dcache = boat_ai.load_daily_cache_file()
    if dcache.get("date") == scan_date_str:
        st.caption(f"⚡ 朝ロボット先取り済（{dcache.get('updated_at', '')}）：出走表は0秒スキップして最新オッズ＆展示だけ取得します！")

    range_choice = pick_chips(
        "スキャン範囲",
        ["全12R（おすすめ・安定2並列）", "前半 1R〜6R", "後半 7R〜12R"],
        "全12R（おすすめ・安定2並列）",
        key="chips_scan_range",
    )
    if range_choice.startswith("前半"):
        s_start, s_end = 1, 6
    elif range_choice.startswith("後半"):
        s_start, s_end = 7, 12
    else:
        s_start, s_end = 1, 12

    with st.expander("別の日付に変更する", expanded=False):
        new_s_date = st.date_input("開催日（変更するとその日の開催場に自動切替）", value=scan_date, key="scan_date")
        scan_date_str = new_s_date.strftime("%Y%m%d")

    scan_cache_key = f"{scan_date_str}_{scan_place}"
    scan_store = get_shared_cache()["scan"]
    cached_scan_for_place = scan_store.get(scan_cache_key)

    # すでにスキャン済のレース場一覧を表示
    scanned_places_today = [
        k.split("_", 1)[1] for k in scan_store.keys()
        if k.startswith(f"{scan_date_str}_")
    ]
    if scanned_places_today:
        st.caption("⚡ スキャン済（タップで0秒表示）：" + "・".join(scanned_places_today))

    if cached_scan_for_place:
        scan_btn_label = f"🔄 {scan_place} {s_start}R〜{s_end}R を最新オッズで再スキャン（読込済）"
        scan_btn_type = "secondary"
    else:
        scan_btn_label = f"🔍 {scan_place} {s_start}R〜{s_end}R のお宝レースを探す"
        scan_btn_type = "primary"

    scan_run = st.button(
        scan_btn_label,
        type=scan_btn_type,
        use_container_width=True,
    )

    if scan_run:
        target_rs = list(range(s_start, s_end + 1))
        found_items, elapsed, cache_hits = run_balanced_scan(
            scan_date_str, scan_place, target_rs, ai_weights,
            force_refresh=bool(cached_scan_for_place),
        )
        new_sr = {
            "place": scan_place, "date_str": scan_date_str, "target_rs": target_rs,
            "items": found_items, "elapsed": elapsed, "cache_hits": cache_hits,
            "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
        }
        st.session_state["scan_result"] = new_sr
        scan_store[scan_cache_key] = new_sr
        _prune_cache(scan_store, 36)
        _register_scan_items_to_predict_cache(found_items)
        st.session_state.pop("note_pack_result", None)
        get_shared_cache()["note_pack"].pop(scan_cache_key, None)
    elif cached_scan_for_place:
        # この場が既にスキャン済なら0秒で即切替！
        st.session_state["scan_result"] = cached_scan_for_place
        if scan_cache_key in get_shared_cache()["note_pack"]:
            st.session_state["note_pack_result"] = get_shared_cache()["note_pack"][scan_cache_key]
        else:
            st.session_state.pop("note_pack_result", None)

    sr = st.session_state.get("scan_result")
    if not sr:
        st.markdown(
            '<div class="guide-card">'
            '<div class="guide-title">🔍 お宝スキャナー ＆ noteパック自動作成</div>'
            '<div class="guide-step"><b>1.</b> 開催場をスキャンして、期待値の高い「お宝レース」をランキング表示</div>'
            '<div class="guide-step"><b>2.</b> 自信度S・Aの数レースを選んで<b>「📝 noteパック記事＆X告知」</b>を1タップで自動作成！</div>'
            '<div class="guide-step"><b>3.</b> パスワード不要で、あなたのnote＆Xへそのままワンタップ投稿できます</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        items = sr["items"]
        if not items:
            st.markdown(
                '<div class="empty-box">対象レースを取得できませんでした。開催日と開催場を確認してください。</div>',
                unsafe_allow_html=True,
            )
        else:
            hot_cnt = sum(1 for it in items if it["ev_list"] and it["danger"]["level"] != "RED")
            st.markdown(
                f'<div class="race-hero">'
                f'<div class="race-hero-top">'
                f'<div class="race-hero-name">🔍 {sr["place"]} お宝ランキング</div>'
                f'<div class="race-hero-date">{sr.get("updated_hm", "")}更新（{sr.get("elapsed", 0)}秒）</div>'
                f'</div>'
                f'<div class="chip-row">'
                f'<span class="info-chip info-chip-ok">狙い目候補 {hot_cnt}レース発見</span>'
                f'<span class="info-chip info-chip-boost">{len(items)}R 安定スキャン完了</span>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            if st.button(
                f"🔄 {sr['place']} の最新オッズ＆展示だけ手直し更新",
                use_container_width=True, key="btn_rescan_quick",
            ):
                t_rs = sr.get("target_rs") or [it["race"] for it in items]
                found_items, elapsed, cache_hits = run_balanced_scan(
                    sr["date_str"], sr["place"], t_rs, ai_weights, force_refresh=True
                )
                refreshed_sr = {
                    "place": sr["place"], "date_str": sr["date_str"], "target_rs": t_rs,
                    "items": found_items, "elapsed": elapsed, "cache_hits": cache_hits,
                    "updated_hm": datetime.datetime.now(JST).strftime("%H:%M"),
                }
                s_k = f"{sr['date_str']}_{sr['place']}"
                st.session_state["scan_result"] = refreshed_sr
                get_shared_cache()["scan"][s_k] = refreshed_sr
                _register_scan_items_to_predict_cache(found_items)
                st.session_state.pop("note_pack_result", None)
                get_shared_cache()["note_pack"].pop(s_k, None)
                st.rerun()

            # ========================================================
            # 📦 noteお宝パック記事 ＆ Xワンタップ連携パネル
            # ========================================================
            st.markdown(
                '<div class="pack-banner">'
                '<div class="pack-banner-title">📦 noteお宝パック ＆ Xワンタップ告知</div>'
                '<div class="pack-banner-sub">データ重視のクールなプロ記事（無料エリア＋有料エリア）とX告知文を1タップで自動作成します。</div>'
                '</div>',
                unsafe_allow_html=True,
            )

            np_existing = st.session_state.get("note_pack_result")
            with st.expander(
                "📝 お宝数レースを選んで note記事＆X告知を作る",
                expanded=bool(np_existing),
            ):
                item_by_rno = {it["race"]: it for it in items}
                rno_options = [it["race"] for it in items]

                # おすすめ初期選択：お宝あり＆赤信号以外の上位3〜4レース
                hot_default = [
                    it["race"] for it in items
                    if it["ev_list"] and it["danger"]["level"] != "RED"
                ][:4]
                if not hot_default:
                    hot_default = rno_options[:3]

                picked_rnos = st.multiselect(
                    "パックに入れるレースを選ぶ（おすすめ2〜5レース）",
                    options=rno_options,
                    default=hot_default,
                    format_func=lambda r: (
                        f"{r}R｜{item_by_rno[r]['conf']['grade']}・"
                        f"最大EV {item_by_rno[r]['max_ev']:.2f}（{item_by_rno[r]['danger']['icon']}）"
                    ),
                    key=f"pack_sel_{sr['date_str']}_{sr['place']}_{sr.get('updated_hm', '')}",
                )

                pack_budget = st.selectbox(
                    "記事に載せる1レースあたり予算目安",
                    [500, 1000, 2000, 3000],
                    index=1,
                    format_func=lambda y: f"¥{y:,}（トリガミ防止配分）",
                    key="pack_budget_sel",
                )

                gen_pack_btn = st.button(
                    f"📝 選んだ {len(picked_rnos)}レースで note記事＆X告知を作成する",
                    type="primary",
                    use_container_width=True,
                    disabled=(len(picked_rnos) == 0),
                    key="btn_gen_note_pack",
                )

                if gen_pack_btn and picked_rnos:
                    pack_entries = []
                    for rno in sorted(picked_rnos):
                        it = item_by_rno[rno]
                        ev_list = it["ev_list"]
                        detail_map = it["distortion"].get("detail_map", {})
                        odds_map = it["odds_map"]
                        if ev_list:
                            t_items = [
                                {"comb": c, "prob": p, "odd": o, "ev": e, "detail": detail_map.get(c, {})}
                                for c, p, o, e in ev_list[:4]
                            ]
                            f_combos = [c for c, _, _, _ in ev_list[:4]]
                        else:
                            t_items = [
                                {
                                    "comb": c, "prob": p, "odd": odds_map.get(c),
                                    "ev": (p * odds_map[c]) if odds_map.get(c) else 0.0,
                                    "detail": detail_map.get(c, {}),
                                }
                                for c, p in it["top_prob"][:4]
                            ]
                            f_combos = [c for c, _ in it["top_prob"][:4]]

                        alloc = allocate_budget(t_items, pack_budget, mode="even_return")
                        form_str = " ／ ".join(format_formation_lines(f_combos)) if f_combos else "-"
                        pack_entries.append({
                            "race": rno,
                            "data": it["data"],
                            "ranked": it["ranked"],
                            "notes": it["notes"],
                            "conf": it["conf"],
                            "danger": it["danger"],
                            "alloc_rows": alloc["rows"],
                            "fallback_combos": it["top_prob"][:4],
                            "formation_str": form_str,
                        })

                    with st.spinner(f"クールなプロ記事（{len(pack_entries)}Rパック）＆X告知文を作成中..."):
                        np_res = gemini_analyst.generate_note_pack(
                            sr["place"], sr["date_str"], pack_entries, budget_yen=pack_budget
                        )
                    if np_res.get("ok"):
                        st.session_state["note_pack_result"] = np_res
                        get_shared_cache()["note_pack"][f"{sr['date_str']}_{sr['place']}"] = np_res
                        st.rerun()
                    else:
                        st.error(f"作成に失敗しました：{np_res.get('error')}")

                np_res = st.session_state.get("note_pack_result")
                if np_res and np_res.get("ok"):
                    st.markdown(
                        '<div class="sec-label"><span>① noteに貼り付ける（右上のコピーボタンで1タップ）</span><span class="sec-sub">有料ラインを引いて公開</span></div>',
                        unsafe_allow_html=True,
                    )
                    st.caption("▼ 記事タイトル")
                    st.code(np_res["title"], language=None)
                    st.caption("▼ 記事本文（━━━ここから有料エリア━━━ の位置でnoteの有料ラインを引いてください）")
                    st.code(np_res["body"], language=None)

                    st.link_button(
                        "📝 noteの新規投稿画面を開く（貼って公開する）",
                        "https://note.com/notes/new",
                        use_container_width=True,
                    )

                    st.markdown(
                        '<div class="sec-label"><span>② X（旧Twitter）でワンタップ告知</span><span class="sec-sub">URLを貼ると自動合体</span></div>',
                        unsafe_allow_html=True,
                    )
                    note_url_input = st.text_input(
                        "公開したnoteのURL（任意・貼ると告知文の下に自動でくっつきます）",
                        placeholder="https://note.com/...",
                        key="pack_note_url_input",
                    ).strip()

                    final_x_text = np_res["x_post"]
                    if note_url_input:
                        final_x_text = f"{final_x_text}\n{note_url_input}"

                    st.code(final_x_text, language=None)
                    x_share_url = f"https://twitter.com/intent/tweet?text={urllib.parse.quote(final_x_text)}"
                    st.link_button(
                        "🐦 Xを開いてこのままポストする",
                        x_share_url,
                        use_container_width=True,
                    )

            def jump_to_race(item_obj: dict):
                st.session_state["selected_place"] = item_obj["place"]
                st.session_state["race_no"] = item_obj["race"]
                st.session_state.pop(f"chips_pred_{item_obj['date_str']}", None)
                st.session_state.pop("chips_race_no", None)
                r_key = f"{item_obj['date_str']}_{item_obj['place']}_{item_obj['race']}"
                prev = _get_predict_cache(r_key) or {}
                jumped = {
                    "place": item_obj["place"], "race": item_obj["race"],
                    "date_str": item_obj["date_str"], "data": item_obj["data"],
                    "ranked": item_obj["ranked"], "notes": item_obj["notes"],
                    "top_prob": item_obj["top_prob"], "ev_list": item_obj["ev_list"],
                    "distortion": item_obj["distortion"], "danger": item_obj["danger"],
                    "odds_move": item_obj["odds_move"], "odds_map": item_obj["odds_map"],
                    "orig_exhibit": prev.get("orig_exhibit") or item_obj.get("orig_exhibit", {}),
                    "boaters": prev.get("boaters", []),
                    "use_ai": prev.get("use_ai", False),
                    "ai_report": prev.get("ai_report", ""),
                    "updated_hm": prev.get("updated_hm") or datetime.datetime.now(JST).strftime("%H:%M"),
                }
                st.session_state["last_result"] = jumped
                _save_predict_cache(r_key, jumped)
                st.session_state["active_mode"] = "predict"
                st.session_state["nav_mode_pills"] = MODE_TO_LABEL["predict"]

            hot_only_lbl = f"🔥 狙い目のみ（{hot_cnt}R）"
            all_lbl = f"全{len(items)}Rを表示"
            default_scan_view = hot_only_lbl if hot_cnt > 0 else all_lbl
            scan_view = pick_chips(
                "表示絞り込み",
                [hot_only_lbl, all_lbl],
                default_scan_view,
                key=f"chips_scan_filter_{sr['date_str']}_{sr['place']}",
            )
            display_scan_items = (
                [it for it in items if it["ev_list"] and it["danger"]["level"] != "RED"]
                if scan_view == hot_only_lbl else items
            )
            if not display_scan_items:
                st.caption("狙い目候補（青/黄信号＆お宝EVあり）がありません。上の「全Rを表示」で全レースを確認できます。")

            for idx, it in enumerate(display_scan_items, start=1):
                conf = it["conf"]
                danger = it["danger"]
                ev_list = it["ev_list"]
                is_hot = bool(ev_list) and danger["level"] != "RED"
                card_cls = (
                    "scan-card scan-card-red" if danger["level"] == "RED"
                    else ("scan-card scan-card-hot" if is_hot else "scan-card")
                )

                ex_tag = "直前済" if it["data"].get("beforeinfo_updated") else "出走表のみ"
                if ev_list:
                    best_c, _, best_o, best_ev = ev_list[0]
                    best_txt = f"筆頭お宝 <b>{best_c[0]}-{best_c[1]}-{best_c[2]}</b>（{best_o:.1f}倍 / EV {best_ev:.2f}）ほか計{min(len(ev_list), 4)}点"
                elif it["odds_map"]:
                    best_txt = "お宝買い目なし（見送り寄り）"
                else:
                    best_txt = "オッズ未発売"

                top1 = it["ranked"][0] if it["ranked"] else None
                honmei_s = f"本命 {top1['boat']}号艇 {top1['name']} ({top1['win_prob']*100:.0f}%)" if top1 else ""

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="scan-head">'
                    f'<div style="display:flex;align-items:center;gap:8px;">'
                    f'<span style="font-size:17px;font-weight:900;color:#0F172A;">#{idx} {it["race"]}R</span>'
                    f'<span class="conf-badge {conf["cls"]}">{conf["grade"]}</span>'
                    f'</div>'
                    f'<span style="font-size:11.5px;font-weight:800;color:#475569;">{danger["icon"]} · {ex_tag}</span>'
                    f'</div>'
                    f'<div class="scan-meta">{honmei_s}<br>{best_txt}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                st.button(
                    f"🎯 {it['place']} {it['race']}R の買い目・資金配分を開く",
                    key=f"jump_scan_{idx}_{it['race']}",
                    on_click=jump_to_race, args=(it,), use_container_width=True,
                )


# ============================================================
# モード3：📊 答え合わせ ＆ 自律学習
# ============================================================
elif active_mode == "backtest":
    render_venue_ranking_panel(ai_weights)
    bt_picked_date = st.session_state.get("bt_date", today_jst)
    bt_place = render_place_selector(bt_picked_date, "bt_selected_place", "bt", "① 答え合わせする場")
    bt_date_str = bt_picked_date.strftime("%Y%m%d")

    with st.expander("別の日付に変更する", expanded=False):
        new_bt_date = st.date_input("開催日（変更するとその日の開催場に自動切替）", value=bt_picked_date, key="bt_date")
        bt_date_str = new_bt_date.strftime("%Y%m%d")

    rc1, rc2 = st.columns(2)
    with rc1:
        start_r = st.selectbox(
            "開始R", list(range(1, 13)), index=0, format_func=lambda x: f"{x}R から", key="bt_start_r"
        )
    with rc2:
        if "bt_end_r" not in st.session_state or st.session_state["bt_end_r"] < start_r:
            st.session_state["bt_end_r"] = 12
        end_r = st.selectbox(
            "終了R", list(range(start_r, 13)), format_func=lambda x: f"{x}R まで", key="bt_end_r"
        )

    stop_on_unfinished = st.toggle("未終了レースが出たら自動ストップ", value=True)

    bt_cache_key = f"{bt_date_str}_{bt_place}"
    bt_store = get_shared_cache()["backtest"]
    bt_race_store = get_shared_cache()["bt_race"]
    cached_bt_for_place = bt_store.get(bt_cache_key)

    bt_places_today = [
        k.split("_", 1)[1] for k in bt_store.keys()
        if k.startswith(f"{bt_date_str}_")
    ]
    if bt_places_today:
        st.caption("⚡ 答え合わせ済（タップで0秒表示）：" + "・".join(bt_places_today))

    if cached_bt_for_place:
        bt_btn_label = f"🔄 {bt_place} {start_r}R〜{end_r}R の最新結果を追記チェック（読込済）"
        bt_btn_type = "secondary"
    else:
        bt_btn_label = f"📊 {bt_place} {start_r}R〜{end_r}R を答え合わせする"
        bt_btn_type = "primary"

    bt_run = st.button(
        bt_btn_label,
        type=bt_btn_type, use_container_width=True,
    )

    if bt_run:
        jcd = boat_ai.PLACES[bt_place]
        pt_bt = ProgressTracker(f"{bt_place} の答え合わせを開始します...")
        rows = []
        errors = []
        target_races = list(range(start_r, end_r + 1))
        total_targets = max(len(target_races), 1)
        w_sig = json.dumps(ai_weights, sort_keys=True)

        for idx_r, rno in enumerate(target_races, start=1):
            pct_bt = int((idx_r - 1) / total_targets * 100)
            br_key = f"{bt_date_str}_{bt_place}_{rno}_{hash(w_sig)}"
            cached_r = bt_race_store.get(br_key)
            if cached_r and cached_r.get("finished"):
                rows.append(cached_r)
                pt_bt.update(int(idx_r / total_targets * 100), f"{bt_place} {rno}R はキャッシュ読込済 ({idx_r}/{total_targets})")
                continue

            pt_bt.update(max(5, pct_bt), f"{bt_place} {rno}R の結果を取得中… ({idx_r}/{total_targets})")
            try:
                ev_res = boat_ai.evaluate_race(
                    bt_date_str, jcd, bt_place, rno, bet_unit=100, weights=ai_weights
                )
                if ev_res.get("finished"):
                    rows.append(ev_res)
                    bt_race_store[br_key] = ev_res
                    _prune_cache(bt_race_store, 240)
                else:
                    errors.append(f"{rno}R: {ev_res.get('reason', '未終了')}")
                    if stop_on_unfinished:
                        break
            except Exception as e:
                errors.append(f"{rno}R エラー: {e}")
            pt_bt.update(int(idx_r / total_targets * 100), f"{bt_place} {rno}R 完了 ({idx_r}/{total_targets})")
            time.sleep(0.25)

        pt_bt.done(f"{bt_place} の答え合わせ完了（{len(rows)}R集計）")

        new_bt = {
            "place": bt_place, "date_str": bt_date_str,
            "start_r": start_r, "end_r": end_r, "rows": rows, "errors": errors,
        }
        st.session_state["backtest_result"] = new_bt
        bt_store[bt_cache_key] = new_bt
        _prune_cache(bt_store, 36)
        st.session_state.pop("learn_preview", None)
    elif cached_bt_for_place:
        st.session_state["backtest_result"] = cached_bt_for_place

    bt = st.session_state.get("backtest_result")
    if not bt:
        st.markdown(
            '<div class="guide-card">'
            '<div class="guide-title">📊 答え合わせ＆自律学習</div>'
            '<div class="guide-step"><b>1.</b> 終わったレースをまとめて集計して回収率をチェック</div>'
            '<div class="guide-step"><b>2.</b> 毎晩23:15に自動ロボットが全場・全Rを裏で学習してくれます</div>'
            '<div class="guide-step"><b>3.</b> 結果からワンタップでX用の結果・反省ポストも作れます！</div>'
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
                f'<span style="font-size:11.5px;color:#DC2626;">{err_detail}</span></div>',
                unsafe_allow_html=True,
            )
        else:
            total_races = len(rows)
            first_r, last_r = rows[0]["race"], rows[-1]["race"]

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

            with st.expander("🐦 X用の結果・反省ポストをワンタップ作成", expanded=False):
                bt_x_text = gemini_analyst.build_backtest_x_post(bt["place"], bt["date_str"], rows)
                st.code(bt_x_text, language=None)
                bt_x_url = f"https://twitter.com/intent/tweet?text={urllib.parse.quote(bt_x_text)}"
                st.link_button("🐦 Xを開いてこのまま結果ポストする", bt_x_url, use_container_width=True)

            st.markdown(
                '<div class="learn-box">'
                '<div class="learn-title">自律学習ループ</div>'
                '<div class="learn-text">この結果からAIが弱点を見つけて、イン・モーター・気象・体重の配点を自動で賢くします。</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("この結果からAIを自律学習させる", use_container_width=True, key="btn_run_learn"):
                records = [r["raw_record"] for r in rows if r.get("raw_record")]
                with st.spinner("最適な配点を計算中..."):
                    st.session_state["learn_preview"] = boat_ai.train_weights_from_races(records, ai_weights)

            lp = st.session_state.get("learn_preview")
            if lp:
                b_m, a_m = lp["before"], lp["after"]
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
                '<div class="sec-label"><span>📋 レース別の答え合わせ</span><span class="sec-sub">ゴールドの下線が的中</span></div>',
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

                top_pill = (
                    f'<span class="bt-pill bt-pill-hit">🎯 的中 {top_diff:+,}円</span>'
                    if r["top_hit"]
                    else f'<span class="bt-pill bt-pill-miss">外れ -{r["top_cost"]:,}円</span>'
                )

                st.markdown(
                    f'<div class="{card_cls}">'
                    f'<div class="bt-race-head">'
                    f'<div style="display:flex;align-items:center;gap:10px;">'
                    f'<span class="bt-race-no">{r["race"]}R</span>{res_badges}</div>'
                    f'<span class="bt-payout">{pay_txt}</span></div>'
                    f'<div class="bt-strat-row">'
                    f'<div style="min-width:0;"><b style="color:#966D1B;">お宝厳選</b>'
                    f'<div class="bt-combos">{format_bet_list(r["ev_bets"], winning_set)}</div></div>{ev_pill}</div>'
                    f'<div class="bt-strat-row">'
                    f'<div style="min-width:0;"><b style="color:#141519;">的中重視6点</b>'
                    f'<div class="bt-combos">{format_bet_list(r["top_bets"], winning_set)}</div></div>{top_pill}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


# ============================================================
# モード4：🧠 AI脳みそ管理
# ============================================================
else:
    st.markdown(
        f'<div class="race-hero">'
        f'<div class="race-hero-top">'
        f'<div class="race-hero-name">AI 脳みそステータス</div>'
        f'<div class="race-hero-date">更新: {ai_weights.get("last_updated") or "初期状態"}</div>'
        f'</div>'
        f'<div class="race-hero-sub">毎晩の自動ロボット＆答え合わせ学習で進化した、今のAIの配点バランスです。</div>'
        f'<div class="chip-row">'
        f'<span class="info-chip info-chip-ok">累計学習レース：{ai_weights.get("trained_races", 0)}R</span>'
        f'<span class="info-chip">自動ロボット 毎日23:15稼働（全場）</span>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    if st.button("🔄 GitHubに保存された最新の脳みそ＆厳選プロファイルを再読込", use_container_width=True, key="btn_reload_weights"):
        st.session_state["ai_weights"] = boat_ai.load_weights()
        load_selection_profile_cached.clear()
        st.success("最新の脳みそ＆厳選プロファイルを読み込みました！")
        time.sleep(0.5)
        st.rerun()

    sel_p_view = load_selection_profile_cached(f"{ai_weights.get('trained_races', 0)}_{ai_weights.get('last_updated', '')}")
    if sel_p_view.get("trained_races", 0) > 0:
        bands_v = sel_p_view.get("fav_odds_bands") or {}
        band_parts = []
        for bk, short_lbl in (("low", "〜7倍"), ("mid", "7〜12倍"), ("high", "12倍〜")):
            bi = bands_v.get(bk) or {}
            if bi.get("races", 0) > 0:
                band_parts.append(f"{short_lbl}:回収{bi.get('roi', 0.0):.0f}%({bi.get('bonus', 0.0):+.1f})")
        band_html = f"<br>1番人気帯：{' ／ '.join(band_parts)}" if band_parts else ""
        r7_v = sel_p_view.get("recent_7d") or {}
        r7_html = (
            f"<br>直近7日({r7_v['races']}R)：イン{r7_v.get('in_rate', 0.0):.0f}% · 2差し{r7_v.get('sashi2_rate', 0.0):.0f}% · まくり{r7_v.get('makuri_rate', 0.0):.0f}%"
            if r7_v.get("races", 0) > 0 else ""
        )
        st.markdown(
            f'<div class="learn-box">'
            f'<div class="learn-title">🏆 厳選TOP10・会場別厳選の毎日学習プロファイル（135%版）</div>'
            f'<div class="learn-text">'
            f'累計 <b>{sel_p_view["trained_races"]}R</b> を解析済（更新: {sel_p_view.get("updated_at", "-")}）<br>'
            f'非ガミり的中率：<b>{sel_p_view.get("global_non_torigami_rate", 0.0):.1f}%</b> ／ 6点回収率：<b>{sel_p_view.get("global_top6_roi", 0.0):.1f}%</b>'
            f'{band_html}{r7_html}'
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
        '<div class="sec-label"><span>💾 脳みそのバックアップ ＆ 復元</span><span class="sec-sub">手動保存用</span></div>',
        unsafe_allow_html=True,
    )
    c_dl, c_rst = st.columns(2)
    with c_dl:
        weights_json = json.dumps(ai_weights, ensure_ascii=False, indent=2)
        st.download_button(
            "💾 学習データを保存", data=weights_json, file_name="ai_weights.json",
            mime="application/json", use_container_width=True,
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
