#!/usr/bin/env python3
"""
BOAT AI 朝の爆速先読みロボット（daily_prefetch.py）
毎朝7:30/8:15に本日開催の全場・全12Rの出走表だけを先読みして daily_cache.json に保存します。
※直前展示とオッズはアプリ側で毎回ライブ取得するため、予想精度は100%落ちません。
"""
import datetime
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boat_ai

JST = datetime.timezone(datetime.timedelta(hours=9))
CACHE_FILE = boat_ai.DAILY_CACHE_FILE
MAX_WORKERS = 4


def _fetch_one(date_str: str, place: str, jcd: str, race: int):
    try:
        data = boat_ai.parse_racelist(
            date_str, jcd, race, use_daily_cache=False, retries=2, timeout=(8, 18)
        )
        data["place"] = place
        return f"{jcd}_{race:02d}", data
    except Exception:
        return f"{jcd}_{race:02d}", None


def main():
    t0 = time.time()
    now_jst = datetime.datetime.now(JST)
    today_str = now_jst.strftime("%Y%m%d")
    print(f"⚡ BOAT AI 朝の爆速先読みロボット起動 ({now_jst.strftime('%Y/%m/%d %H:%M')} JST)")

    info = boat_ai.fetch_active_places_safe(today_str)
    active_places = info.get("active", [])
    canceled_places = info.get("canceled", [])
    print(f"📅 {today_str}: 開催 {len(active_places)}場 ({'・'.join(active_places)}) / 中止 {len(canceled_places)}場")

    if not active_places:
        print("ℹ️ 本日の開催場がまだ公開されていません。スキップします。")
        return

    # すでに今日分のキャッシュがあれば引き継いで未取得分だけ埋める
    existing = {}
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict) and old.get("date") == today_str:
                existing = old.get("races") or {}
        except Exception:
            existing = {}

    races_map = dict(existing)
    tasks = []
    for place in active_places:
        jcd = boat_ai.PLACES[place]
        for r in range(1, 13):
            k = f"{jcd}_{r:02d}"
            if k not in races_map:
                tasks.append((place, jcd, r))

    print(f"🚀 先読み対象: {len(tasks)}R（既存キャッシュ: {len(races_map)}R）")
    added = 0
    if tasks:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futs = [ex.submit(_fetch_one, today_str, p, j, r) for (p, j, r) in tasks]
            for fut in as_completed(futs):
                k, data = fut.result()
                if data:
                    races_map[k] = data
                    added += 1

    payload = {
        "date": today_str,
        "updated_at": now_jst.strftime("%Y/%m/%d %H:%M JST"),
        "active_places": active_places,
        "canceled_places": canceled_places,
        "races": races_map,
    }
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    elapsed = round(time.time() - t0, 1)
    print(f"✅ 先読み完了！ 新規+{added}R / 合計{len(races_map)}R を {CACHE_FILE} に保存（所要 {elapsed}秒）")


if __name__ == "__main__":
    main()
