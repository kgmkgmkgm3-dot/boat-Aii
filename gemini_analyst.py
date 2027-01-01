import os
import requests

CANDIDATE_MODELS = [
    "gemini-flash-latest",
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
) -> str:
    lines = []
    lines.append(f"対象レース: {data['date']} {data['place']} 第{data['race']}R（{data.get('title', '')}）")
    if data.get("weather"):
        w_items = [f"{k}:{v}" for k, v in data["weather"].items() if k != "風向コード"]
        lines.append("水面気象: " + " / ".join(w_items))
    if boaters_picks:
        lines.append("参考情報（ボーターズ注目艇・優先順）: " + " > ".join(f"{n}号艇" for n in boaters_picks))
    if weights and weights.get("trained_races", 0) > 0:
        lines.append(
            f"AI学習ステータス: 過去{weights['trained_races']}Rから自律調整済 "
            f"(イン:{weights['in_strength_mult']:.2f} / 機力:{weights['motor_mult']:.2f} / 気象:{weights['weather_mult']:.2f})"
        )

    lines.append("\n【6艇データ（出走表＋直前情報＋AI数値スコア）】")
    score_map = {r["boat"]: r for r in ranked}
    for b in data["boats"]:
        r = score_map.get(b["boat"], {})
        lines.append(
            f"{b['boat']}号艇 {b['name']}({b['class']}) | 進入:{r.get('course')}C | "
            f"全国:{b['nat_win']} 当地:{b['loc_win']} | F/L:{b['F']}/{b['L']} 平均ST:{b['st_avg']} | "
            f"モータ2連:{b['motor_2ren']}% | 展示:{b['exhibit_time']} チルト:{b['tilt']} 展示ST:{b['st_exhibit']} 部品:{b['parts']} | "
            f"AI勝率:{r.get('win_prob', 0)*100:.1f}%"
        )

    if notes:
        lines.append("\n【自動検知した気象・直前ポイント】")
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
以下の実データ・リアルタイム気象補正・市場オッズの歪みデータをもとに、シビアかつ具体的な展開予想と最終買い目を出してください。
※当たらない大穴を無理に煽らず、妙味がなければハッキリ「見送り（ケン）」と判定してください。
※「売れすぎ注意」に挙がっている買い目は、本当に買う価値があるか厳しくチェックしてください。
※【狙い目・お宝】枠には原則『期待値1.0以上』の組み合わせのみを選び、強風・荒れ水面時は3着の外枠（5・6号艇）ヒモ荒れも必ず検討してください。

{race_summary}

以下のフォーマットで簡潔かつ鋭く回答してください：

1. 【勝負度判定】：S（勝負） / A（狙い目） / B（小額） / 見送り（ケン） と理由を1〜2行で
2. 【1マーク展開シナリオ】：イン逃げ濃厚か、差し・まくり・カド一撃があるか（風向・風速・波高・気温×モーター・F持ち・展示タイムを踏まえて3〜4行で）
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
