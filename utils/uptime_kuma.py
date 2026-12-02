# -*- coding: utf-8 -*-
import asyncio
import os

import aiohttp


async def kuma_heartbeat():
    push_url = os.getenv("UPTIME_KUMA_PUSH_URL")
    if not push_url:
        print("[KUMA] UPTIME_KUMA_PUSH_URL が未設定のためハートビートを無効化")
        return

    print("[KUMA] ハートビート開始")
    timeout = aiohttp.ClientTimeout(total=10)
    # 60秒ごとにセッションを作り直すと毎回 TCP/TLS 接続が発生するため、使い回す。
    async with aiohttp.ClientSession(timeout=timeout) as session:
        while True:
            try:
                async with session.get(push_url):
                    pass
            except Exception as e:
                print(f"[KUMA] heartbeat failed: {type(e).__name__}")
            await asyncio.sleep(60)
