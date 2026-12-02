# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Optional

from aiohttp import ClientSession, ClientTimeout


class SharedSessionMixin:
    """外部APIクライアントで aiohttp.ClientSession を使い回すための共通処理。

    以前は Deezer / Spotify / Last.fm のリクエストごとに ClientSession を作成・破棄しており、
    コネクションプールと DNS キャッシュが毎回捨てられ、プレイリスト展開や
    スクロブルのたびに TCP/TLS 接続をやり直していた。

    セッションはイベントループ上で作る必要があるため、初回利用時に遅延生成する。
    """

    _session: Optional[ClientSession] = None
    session_timeout: float = 30

    async def get_session(self) -> ClientSession:
        if self._session is None or self._session.closed:
            self._session = ClientSession(timeout=ClientTimeout(total=self.session_timeout))
        return self._session

    async def close(self):
        if self._session is not None and not self._session.closed:
            await self._session.close()
