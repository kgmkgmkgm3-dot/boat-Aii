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

        lines.append(
            f"{b['boat']}号艇 {b['name']}({b['class']}) | 進入:{r.get('course')}C | 体重:{wt_s} | "
            f"全国:{b['nat_win']}(2連{b.get('nat_2ren')}%) 当地:{b['loc_win']}(2連{b.get('loc_2ren')}%) | "
            f"F/L:{b['F']}/{b['L']} 平均ST:{b['st_avg']} | "
            f"モータ2連:{b['motor_2ren']}% | 展示:{b['exhibit_time']} チルト:{b['tilt']} 展示ST:{b['st_exhibit']} 部品:{b['parts']}"
            f"{orig_s} | AI勝率:{r.get('win_prob', 0)*100:.1f}%"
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

    return f"""あなたは競艇（ボートレース）の回収率重視のプロ予想家兼データアナリストです。
以下の実データ・24場の水質プロファイル・体重差・オリジナル展示（1周/回り足/直線）・壁の厚さ分析・市場オッズの歪みをもとに、シビアかつ具体的な展開予想と最終買い目を出してください。
※当たらない大穴を無理に煽らず、妙味がなければハッキリ「見送り（ケン）」と判定してください。
※オリジナル展示データがある場合は、必ず「1周・回り足（出足）・直線（伸び足）」の優劣を展開推理の核にしてください。
※「2コースの壁の厚さ（F持ち・ST）」と「体重×水質」と「売れすぎ注意の罠」も織り込んでください。

{race_summary}

以下のフォーマットで簡潔かつ鋭く回答してください：

1. 【勝負度判定】：S（勝負） / A（狙い目） / B（小額） / 見送り（ケン） と理由を1〜2行で
2. 【1マーク展開シナリオ】：イン逃げ濃厚か、2コース差し・センターまくり・カド一撃があるか（オリジナル展示の足色・水質・風波・壁の厚さを踏まえて3〜4行で）
3. 【最終推奨買い目（計1,000円〜2,000円想定の配分案つき）】：
   - 本線（厚め）
   - 狙い目・お宝（市場の歪み・期待値重視）
   ※「見送り」の場合は買わなくていい理由だけ記載
4. 【リスク・警戒点】：このレースで一番怖い裏目や売れすぎの罠を1〜2行で
"""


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
