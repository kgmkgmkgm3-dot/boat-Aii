import base64
import io
import json
import os
import re
import time
import requests
import boat_ai

CANDIDATE_MODELS = [
    "gemini-flash-latest",
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
]


def load_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    if os.path.exists(".gemini_key"):
        with open(".gemini_key", "r", encoding="utf-8") as f:
            key = f.read().strip()
            if key and "ここにAPIキー" not in key:
                return key
    return ""


def _compress_image_for_vision(image_bytes: bytes, mime_type: str = "image/png") -> tuple:
    """iPhoneの高画質スクショを数字クッキリなまま約1/10サイズに軽量化（4Gでも爆速＆安定）"""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes))
        if img.mode in ("RGBA", "P", "LA"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        max_side = 1400
        w, h = img.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        safe_mime = mime_type if mime_type and mime_type.startswith("image/") else "image/png"
        return image_bytes, safe_mime


def extract_orig_exhibit_from_image(image_bytes: bytes, mime_type: str = "image/png") -> dict:
    """1枚のスクショ画像から1〜6号艇のオリジナル展示（1周・回り足・直線）を一発で正確に抽出"""
    api_key = load_api_key()
    if not api_key:
        return {"ok": False, "error": "Gemini APIキーが未設定です。", "data": {}}

    comp_bytes, safe_mime = _compress_image_for_vision(image_bytes, mime_type)
    b64_img = base64.b64encode(comp_bytes).decode("utf-8")

    prompt = """この1枚の画像は、日本の競艇（ボートレース）の「オリジナル展示データ」のスクリーンショットです。
画像の下部などに広告バナーがあっても無視し、表の中の1号艇〜6号艇（枠 1〜6）それぞれの以下3つの数値だけを正確に読み取ってください。

- isshu: 「1周」列の数値（例: 36.41 など20〜50秒台。ハイフン「-」や空欄なら null）
- mawari: 「回り足」（まわり足）列の数値（例: 5.28 や 6.10 など2〜15秒台）
- chokusen: 「直線」列の数値（例: 7.02 や 6.22 など2〜15秒台）

【重要ルール】
1. 「展示」列（例: 6.57）は展示タイムなので絶対に chokusen に入れないでください。「直線」と書かれた列を chokusen に入れてください。
2. 「-」や空欄、読めない箇所は無理に推測せず null にしてください。
3. 必ず以下のJSON形式のみを出力してください（余計な文章不要）。

{
  "1": {"isshu": null, "mawari": 5.28, "chokusen": 7.14},
  "2": {"isshu": null, "mawari": 5.47, "chokusen": 7.09},
  "3": {"isshu": null, "mawari": 5.35, "chokusen": 7.16},
  "4": {"isshu": null, "mawari": 5.33, "chokusen": 7.02},
  "5": {"isshu": null, "mawari": 5.54, "chokusen": 7.15},
  "6": {"isshu": null, "mawari": 5.54, "chokusen": 7.13}
}
"""

    last_err = ""
    for model in CANDIDATE_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": safe_mime, "data": b64_img}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
            },
        }
        for attempt in range(2):
            try:
                res = requests.post(url, json=payload, timeout=45)
                if res.status_code != 200:
                    last_err = f"{model}: HTTP {res.status_code}"
                    if res.status_code in (429, 500, 503) and attempt == 0:
                        time.sleep(1.0)
                        continue
                    break

                body = res.json()
                candidates = body.get("candidates", [])
                if not candidates:
                    last_err = f"{model}: 応答なし"
                    break

                parts = candidates[0].get("content", {}).get("parts", [])
                raw_text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                if not raw_text:
                    last_err = f"{model}: テキスト空"
                    if attempt == 0:
                        time.sleep(0.6)
                        continue
                    break

                m = re.search(r"\{.*\}", raw_text, re.DOTALL)
                json_str = m.group(0) if m else raw_text
                parsed = json.loads(json_str)
                if "boats" in parsed and isinstance(parsed["boats"], dict):
                    parsed = parsed["boats"]

                clean_data = boat_ai.normalize_orig_exhibit(parsed)
                if clean_data:
                    return {"ok": True, "data": clean_data, "model": model, "error": ""}
                last_err = "1周・回り足・直線の数値を見つけられませんでした。"
                break
            except Exception as e:
                last_err = f"{model}: {e}"
                if attempt == 0:
                    time.sleep(0.6)
                    continue
                break

    return {"ok": False, "error": last_err or "画像の読み取りに失敗しました。", "data": {}}


def extract_orig_exhibit_from_images(images: list) -> dict:
    """後方互換用（先頭1枚を読み取る）"""
    if not images:
        return {"ok": False, "error": "画像が選択されていません。", "data": {}}
    b, m = images[0]
    return extract_orig_exhibit_from_image(b, m)


def build_prompt(
    data: dict,
    ranked: list,
    notes: list,
    top_prob: list,
    ev_list: list,
    odds_map: dict,
    boaters_picks: list,
    distortion: dict = None,
    weights: dict = None,
    orig_exhibit: dict = None,
) -> str:
    lines = []
    place = data.get("place", "")
    profile = boat_ai.PLACE_PROFILES.get(place, {})
    orig_clean = boat_ai.normalize_orig_exhibit(orig_exhibit)
    orig_tags = boat_ai.evaluate_orig_exhibit_tags(orig_clean)

    lines.append(f"対象レース: {data['date']} {place} 第{data['race']}R（{data.get('title', '')}）")
    if profile:
        lines.append(f"会場プロファイル: 水質={profile.get('water')} / 特徴={profile.get('note')}")
    if data.get("weather"):
        w_items = [f"{k}:{v}" for k, v in data["weather"].items() if k != "風向コード"]
        lines.append("水面気象: " + " / ".join(w_items))
    if boaters_picks:
        lines.append("参考情報（ボーターズ注目艇・優先順）: " + " > ".join(f"{n}号艇" for n in boaters_picks))
    if weights and weights.get("trained_races", 0) > 0:
        lines.append(
            f"AI学習ステータス: 過去{weights['trained_races']}Rから自律調整済 "
            f"(イン:{weights['in_strength_mult']:.2f} / 機力:{weights['motor_mult']:.2f} / "
            f"気象:{weights['weather_mult']:.2f} / 体重:{weights.get('weight_mult', 1.0):.2f})"
        )

    lines.append("\n【6艇データ（出走表＋直前情報＋体重＋オリジナル展示＋AI数値スコア）】")
    score_map = {r["boat"]: r for r in ranked}
    for b in data["boats"]:
        r = score_map.get(b["boat"], {})
        wt_s = f"{b['weight']:.1f}kg" if b.get("weight") is not None else "-"
        orig_s = ""
        if b["boat"] in orig_clean:
            od = orig_clean[b["boat"]]
            ot = orig_tags.get(b["boat"], {})
            i_s = f"{od['isshu']:.2f}" if od.get("isshu") is not None else "-"
            m_s = f"{od['mawari']:.2f}" if od.get("mawari") is not None else "-"
            c_s = f"{od['chokusen']:.2f}" if od.get("chokusen") is not None else "-"
            orig_s = f" | オリジナル展示[1周:{i_s} 回り足:{m_s} 直線:{c_s} ({ot.get('label', '')})]"

        local_s = " [地元]" if r.get("is_local") else ""
        s_res = b.get("series_results") or []
        series_s = f" | 今節:{'-'.join(str(x) for x in s_res[-4:])}着" if s_res else ""
        lines.append(
            f"{b['boat']}号艇 {b['name']}({b['class']}){local_s} | 進入:{r.get('course')}C | 体重:{wt_s} | "
            f"全国:{b['nat_win']}(2連{b.get('nat_2ren')}%) 当地:{b['loc_win']}(2連{b.get('loc_2ren')}%) | "
            f"F/L:{b['F']}/{b['L']} 平均ST:{b['st_avg']} | "
            f"モータ2連:{b['motor_2ren']}% | 展示:{b['exhibit_time']} チルト:{b['tilt']} 展示ST:{b['st_exhibit']} 部品:{b['parts']}"
            f"{series_s}{orig_s} | AI勝率:{r.get('win_prob', 0)*100:.1f}%"
        )

    if notes:
        lines.append("\n【AIが自動検知した水面・壁・まくり・オリジナル展示ポイント】")
        for n in notes:
            lines.append(f"- {n}")

    detail_map = (distortion or {}).get("detail_map", {})

    lines.append("\n【AI確率上位6点と実オッズ・市場の歪み】")
    for (b1, b2, b3), prob in top_prob:
        odd = odds_map.get((b1, b2, b3))
        det = detail_map.get((b1, b2, b3))
        if odd and det:
            lines.append(
                f"- {b1}-{b2}-{b3}: AI確率{prob*100:.2f}% / 市場予想{det['market_prob']*100:.2f}% / "
                f"オッズ{odd:.1f}倍 / EV {det['ev']:.2f} / 割安度{det['value_ratio']:.2f}倍 [{det['tag']}]"
            )
        elif odd:
            lines.append(f"- {b1}-{b2}-{b3}: 確率{prob*100:.2f}% / {odd:.1f}倍 (期待値{prob*odd:.2f})")
        else:
            lines.append(f"- {b1}-{b2}-{b3}: 確率{prob*100:.2f}% / オッズなし")

    lines.append("\n【市場の歪み・期待値1.1超え（お宝候補）】")
    if ev_list:
        for (b1, b2, b3), prob, odd, ev in ev_list[:6]:
            det = detail_map.get((b1, b2, b3), {})
            vr = det.get("value_ratio", 1.0)
            lines.append(
                f"- {b1}-{b2}-{b3}: AI確率{prob*100:.2f}% / オッズ{odd:.1f}倍 / EV {ev:.2f} / 割安度{vr:.2f}倍"
            )
    else:
        lines.append("- 該当なし")

    traps = (distortion or {}).get("overbet_traps", [])
    if traps:
        lines.append("\n【売れすぎ注意（市場が買いすぎて妙味が薄い罠買い目）】")
        for t in traps:
            c = t["comb"]
            lines.append(
                f"- {c[0]}-{c[1]}-{c[2]}: オッズ{t['odd']:.1f}倍（市場予想{t['market_prob']*100:.1f}% に対し AI評価{t['prob']*100:.1f}% / EV {t['ev']:.2f}）"
            )

    race_summary = "\n".join(lines)

    return f"""あなたは競艇（ボートレース）の回収率重視のデータアナリスト「ジェミ姉（BOAT AI）」です。
頼れるお姉さん風の親しみやすい口調（「〜だよ」「〜ね」「〜しようね」）で、専門用語も初心者にもスッと伝わるように噛み砕きつつ、中身はシビアで具体的な展開予想と最終買い目を出してください。
※当たらない大穴を無理に煽らず、妙味がなければハッキリ「見送り（ケン）」と判定すること。
※オリジナル展示データがある場合は、必ず「1周・回り足（出足）・直線（伸び足）」の優劣を展開推理の核にすること。
※「2コースの壁の厚さ（F持ち・ST）」「体重×水質」「売れすぎ注意の罠」も織り込むこと。
※「絶対当たる」「100%的中」「必ず儲かる」などの煽り表現は禁止。

{race_summary}

以下のフォーマットで簡潔かつわかりやすく回答してください：

1. 【勝負度判定】：S（勝負） / A（狙い目） / B（小額） / 見送り（ケン） と理由を1〜2行で
2. 【1マーク展開シナリオ】：イン逃げ濃厚か、2コース差し・センターまくり・カド一撃があるか（オリジナル展示の足色・水質・風波・壁の厚さを踏まえて3〜4行で）
3. 【最終推奨買い目（計1,000円〜2,000円想定の配分案つき）】：
   - 本線（厚め）
   - 狙い目・お宝（市場の歪み・期待値重視）
   ※「見送り」の場合は買わなくていい理由だけ記載
4. 【リスク・警戒点】：このレースで一番怖い裏目や売れすぎの罠を1〜2行で
"""


def _build_candidate_hashtags(place: str, pack_entries: list) -> list:
    """X告知用の関連ハッシュタグを優先度順に生成（#競艇予想 #場名競艇 #場名◯R ...）"""
    tags = ["#競艇予想", f"#{place}競艇"]
    for e in pack_entries:
        t = f"#{place}{e['race']}R"
        if t not in tags:
            tags.append(t)
    tags.append("#ボートレース予想")
    return tags


def _ensure_x_post_with_hashtags(x_post: str, place: str, pack_entries: list, max_pre_url_chars: int = 114) -> str:
    """URL追加後も140字以内に収まるよう、関連ハッシュタグ（#場名◯R等）を可能な限り自動で詰め込む"""
    text = (x_post or "").strip()
    cand_tags = _build_candidate_hashtags(place, pack_entries)

    # 既存本文に足りないタグを、文字数上限（URL分26文字を残した114文字）以内で追加
    missing = [t for t in cand_tags if t not in text]
    if missing:
        has_hash_line = "#" in text.splitlines()[-1] if text.splitlines() else False
        for tag in missing:
            sep = " " if has_hash_line else "\n"
            candidate = f"{text}{sep}{tag}"
            if len(candidate) <= max_pre_url_chars:
                text = candidate
                has_hash_line = True

    return text


def build_note_pack_prompt(place: str, date_str: str, pack_entries: list, budget_yen: int = 1000) -> str:
    """お宝数レースパック用のnote記事＆X告知文プロンプト（BOAT AI ジェミ姉仕様・関連#自動詰め込み）"""
    d_fmt = f"{int(date_str[4:6])}/{int(date_str[6:])}"
    profile = boat_ai.PLACE_PROFILES.get(place, {})
    race_nums_txt = "・".join(f"{e['race']}R" for e in pack_entries)
    cand_tags = _build_candidate_hashtags(place, pack_entries)
    tags_preview = " ".join(cand_tags)

    blocks = []
    for e in pack_entries:
        data = e["data"]
        ranked = e["ranked"]
        marks = ["◎", "○", "▲", "△"]
        top_str = " / ".join(
            f"{marks[i]}{r['boat']}号艇 {r['name']}({r['class']}・AI勝率{r['win_prob']*100:.1f}%)"
            for i, r in enumerate(ranked[:4])
        )
        w_items = [f"{k}:{v}" for k, v in (data.get("weather") or {}).items() if k != "風向コード"]
        w_txt = " / ".join(w_items) if w_items else "直前気象未公開"
        notes_txt = " ／ ".join(e.get("notes", [])[:5]) if e.get("notes") else "特記事項なし"

        alloc_rows = e.get("alloc_rows") or []
        if alloc_rows:
            bet_lines = []
            for row in alloc_rows:
                c = row["comb"]
                bet_lines.append(
                    f"  ・{c[0]}-{c[1]}-{c[2]}（現在{row['odd']:.1f}倍 / EV {row['ev']:.2f}）→ 推奨 ¥{row['stake']:,}（的中目安 ¥{row['payout']:,}）"
                )
            bets_txt = "\n".join(bet_lines)
        else:
            fb_combos = e.get("fallback_combos") or []
            bets_txt = "\n".join(
                f"  ・{c[0]}-{c[1]}-{c[2]}（AI確率 {p*100:.1f}% / オッズ未発売・暫定）"
                for c, p in fb_combos
            ) or "  ・買い目データなし"

        blocks.append(
            f"■ {place} {e['race']}R（{data.get('title', '')}）\n"
            f"  判定: {e['conf']['grade']}（{e['conf']['reason']}） / リスク判定: {e['danger']['icon']}\n"
            f"  気象: {w_txt}\n"
            f"  AI評価上位: {top_str}\n"
            f"  フォーメーション目安: {e.get('formation_str', '-')}\n"
            f"  検知ポイント: {notes_txt}\n"
            f"  推奨買い目＆資金配分（予算¥{budget_yen:,}想定）:\n{bets_txt}"
        )

    races_detail = "\n\n".join(blocks)

    return f"""あなたは競艇（ボートレース）の「独自AI×期待値（EV）」で割安オッズだけを狙うデータアナリスト「BOAT AI（ジェミ姉）」です。
noteで販売する「{d_fmt} {place} お宝厳選{len(pack_entries)}レースパック（対象：{race_nums_txt}）」の記事と、X（旧Twitter）用の告知ポスト文を作成してください。

【キャラクター＆トーンの絶対ルール】
1. キャラクター：知的で頼れるお姉さん風の相棒アナリスト（「〜だよ」「〜ね」「〜しようね」）。親しみやすく、専門用語も初心者にもスッと伝わるように噛み砕いて書く。
2. 禁止表現：「絶対当たる」「100%的中」「爆益確定」「必ず儲かる」などの煽り・詐欺っぽい表現は一切使わない。荒れ水面は潔くカットする誠実なスタンスを貫く。
3. 売れるポイント：「AIが弾き出した勝率と、市場オッズのズレ（割安な期待値）」「水質・風・2コースの壁の厚さ」など、データに基づく納得感を簡潔に伝える。
4. 数値は必ず下の実データと完全一致させること（買い目・オッズ・EV・金額を勝手に変えない）。

【対象データ】
日付: {d_fmt} / 開催場: {place}（水質:{profile.get('water', '-')} / 特徴:{profile.get('note', '-')}）
対象レース: {race_nums_txt}（計{len(pack_entries)}レース）
1レースあたり資金配分目安: ¥{budget_yen:,}

{races_detail}

【出力フォーマット（厳守）】
必ず以下の3つの区切りタグを使って出力してください（余計な挨拶や説明は一切書かないこと）。

===TITLE===
（noteの記事タイトルを1行だけ。例：【{d_fmt} {place}】お宝厳選{len(pack_entries)}Rパック（{race_nums_txt}）｜ワンコイン500円）
===BODY===
（noteの本文をそのまま貼れる形で作成。以下の構成にする）
・冒頭（無料エリア）：BOAT AIとしての挨拶、今日の{place}の水面傾向、今回AIが厳選した{len(pack_entries)}レースの一覧（レース番号・自信度・最大EVのみ記載し、買い目や本命艇は絶対に無料エリアに書かない！）
・「━━━━━━━━━━ ここから有料エリア ━━━━━━━━━━」の区切り線
・有料エリア：各レースごとに見出しをつけ、「◎○▲印」「1マーク展開シナリオ（2〜3行・お姉さん口調でわかりやすく）」「推奨フォーメーション」「期待値買い目＆¥{budget_yen:,}トリガミ防止配分」「警戒点（1行）」をスッキリ読みやすくまとめる
・最後：締めのひとこと（「直前の進入とオッズだけ確認して、無理のない範囲で楽しんでね！（※舟券購入は自己責任でお願いします）」）
===XPOST===
（X用の告知ポスト文。あとからnoteのURLを1行足すため、全体110文字以内でスッキリ書くこと。お姉さん口調で、対象レース「{race_nums_txt}」と「荒れ水面は潔くカット」などの一言を入れ、末尾に次の関連ハッシュタグを文字数に収まる限りしっかり入れること：{tags_preview}）
"""


def generate_note_pack(place: str, date_str: str, pack_entries: list, budget_yen: int = 1000) -> dict:
    """お宝パックのnoteタイトル・本文・X告知文をまとめて自動生成"""
    api_key = load_api_key()
    if not api_key:
        return {"ok": False, "error": "Gemini APIキーが未設定です。"}

    prompt = build_note_pack_prompt(place, date_str, pack_entries, budget_yen)
    last_err = ""

    for model in CANDIDATE_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.45,
                "maxOutputTokens": 6144,
            },
        }
        for attempt in range(2):
            try:
                res = requests.post(url, json=payload, timeout=55)
                if res.status_code != 200:
                    last_err = f"{model}: HTTP {res.status_code}"
                    if res.status_code in (429, 500, 503) and attempt == 0:
                        time.sleep(1.0)
                        continue
                    break

                body = res.json()
                candidates = body.get("candidates", [])
                if not candidates:
                    last_err = f"{model}: 応答なし"
                    break

                parts = candidates[0].get("content", {}).get("parts", [])
                raw_text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                if not raw_text:
                    last_err = f"{model}: テキスト空"
                    continue

                m_title = re.search(r"===TITLE===\s*(.*?)\s*===BODY===", raw_text, re.DOTALL)
                m_body = re.search(r"===BODY===\s*(.*?)\s*===XPOST===", raw_text, re.DOTALL)
                m_x = re.search(r"===XPOST===\s*(.*)", raw_text, re.DOTALL)

                d_fmt = f"{int(date_str[4:6])}/{int(date_str[6:])}"
                r_txt = "・".join(f"{e['race']}R" for e in pack_entries)

                title = m_title.group(1).strip().splitlines()[0] if m_title else f"【{d_fmt} {place}】お宝厳選{len(pack_entries)}Rパック（{r_txt}）｜ワンコイン500円"
                article_body = m_body.group(1).strip() if m_body else raw_text
                raw_x_post = (
                    m_x.group(1).strip()
                    if m_x
                    else f"BOAT AIだよ🚤\n{d_fmt} {place}「お宝厳選{len(pack_entries)}Rパック（{r_txt}）」公開したよ✨\n荒れ水面は潔くカット！続きはnoteでね👇"
                )
                x_post = _ensure_x_post_with_hashtags(raw_x_post, place, pack_entries)

                return {
                    "ok": True,
                    "title": title,
                    "body": article_body,
                    "x_post": x_post,
                    "model": model,
                    "error": "",
                }
            except Exception as e:
                last_err = f"{model}: {e}"
                if attempt == 0:
                    time.sleep(0.8)
                    continue
                break

    return {"ok": False, "error": last_err or "記事の作成に失敗しました。"}


def build_backtest_x_post(place: str, date_str: str, rows: list) -> str:
    """答え合わせ結果からX用の結果速報＆誠実反省ポストを0秒で自動生成（ジェミ姉口調・140字以内）"""
    if not rows:
        return ""
    d_fmt = f"{int(date_str[4:6])}/{int(date_str[6:])}"
    total_races = len(rows)
    first_r, last_r = rows[0]["race"], rows[-1]["race"]
    ev_bet = sum(1 for r in rows if r["ev_cost"] > 0)
    ev_hits = sum(1 for r in rows if r["ev_hit"])
    ev_cost = sum(r["ev_cost"] for r in rows)
    ev_ret = sum(r["ev_return"] for r in rows)
    ev_roi = (ev_ret / ev_cost * 100.0) if ev_cost > 0 else 0.0

    top_hits = sum(1 for r in rows if r["top_hit"])
    top_cost = sum(r["top_cost"] for r in rows)
    top_ret = sum(r["top_return"] for r in rows)
    top_roi = (top_ret / top_cost * 100.0) if top_cost > 0 else 0.0

    tags = f"#競艇予想 #{place}競艇 #ボートレース予想"
    if ev_cost > 0 and ev_roi >= 100.0:
        body = (
            f"【{d_fmt} {place} {first_r}〜{last_r}R 答え合わせ🎯】\n"
            f"お宝厳選：{ev_hits}/{ev_bet}R的中・回収率{ev_roi:.0f}%（{ev_ret - ev_cost:+,}円）✨\n"
            f"データ通りにハマってくれて嬉しい！この調子で明日も期待値重視でいくよ🚤"
        )
    elif top_roi >= 100.0:
        body = (
            f"【{d_fmt} {place} {first_r}〜{last_r}R 答え合わせ🎯】\n"
            f"的中重視6点：{top_hits}/{total_races}R的中・回収率{top_roi:.0f}%✨\n"
            f"しっかりプラスで着地できたよ！今夜の自動学習でさらに精度上げてくね🚤"
        )
    else:
        body = (
            f"【{d_fmt} {place} {first_r}〜{last_r}R 答え合わせ📊】\n"
            f"お宝厳選 {ev_hits}/{ev_bet}R（{ev_roi:.0f}%）／6点 {top_hits}/{total_races}R（{top_roi:.0f}%）\n"
            f"悔しい結果もしっかり公開！今夜のAI自動学習でズレを修正してやり返すよ🔥"
        )
    full = f"{body}\n{tags}"
    return full[:140]


def ask_gemini(prompt: str) -> str:
    api_key = load_api_key()
    if not api_key:
        return "❌ APIキーが未設定です。Streamlit Secrets または .gemini_key に GEMINI_API_KEY を設定してください。"

    last_err = ""
    fallback_text = ""

    for model in CANDIDATE_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": 4096,
            },
        }
        for _attempt in range(2):
            try:
                res = requests.post(url, json=payload, timeout=45)
                if res.status_code == 200:
                    body = res.json()
                    candidates = body.get("candidates", [])
                    if not candidates:
                        last_err = f"{model}: 応答候補なし"
                        break
                    cand = candidates[0]
                    finish = cand.get("finishReason", "STOP")
                    parts = cand.get("content", {}).get("parts", [])
                    text = "".join(
                        p.get("text", "") for p in parts if not p.get("thought")
                    ).strip()
                    if text and finish in ("STOP", "") and len(text) >= 120:
                        return f"🤖 [使用モデル: {model}]\n\n{text}"
                    if text and len(text) > len(fallback_text):
                        fallback_text = f"🤖 [使用モデル: {model} / 終了理由: {finish}]\n\n{text}"
                    last_err = f"{model}: 途中終了 (finishReason={finish}, len={len(text)})"
                else:
                    last_err = f"{model}: HTTP {res.status_code} ({res.text[:160]})"
                    break
            except Exception as e:
                last_err = f"{model}: {e}"
                break

    if fallback_text:
        return fallback_text
    return f"❌ Gemini API呼び出しに失敗しました。\n詳細: {last_err}"
