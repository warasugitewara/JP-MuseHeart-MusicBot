# -*- coding: utf-8 -*-
import asyncio
import os
import stat
import tempfile
import unittest
from unittest import mock

import utils.music.audio_sources.spotify as spotify


class FakeResponse:

    def __init__(self, status, data):
        self.status = status
        self._data = data
        self.url = "https://api.spotify.com/v1/x"

    async def json(self, content_type=None):
        return self._data

    def raise_for_status(self):
        raise RuntimeError(f"HTTP {self.status}")

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


class FakeSession:
    closed = False

    def __init__(self, token_response, get_status):
        self.token_response = token_response
        self.get_status = get_status
        self.posts = 0
        self.gets = 0

    def post(self, *args, **kwargs):
        self.posts += 1
        return FakeResponse(200, self.token_response)

    def get(self, *args, **kwargs):
        self.gets += 1
        return FakeResponse(self.get_status, {"ok": 1})


class SpotifyClientTest(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.cache_file = os.path.join(tempfile.mkdtemp(), "spotify_cache.json")
        patcher = mock.patch.object(spotify, "spotify_cache_file", self.cache_file)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def run_requests(self, token_response, get_status, count=5):
        client = spotify.SpotifyClient("id", "secret")
        client.spotify_cache = {}
        session = FakeSession(token_response, get_status)
        client._session = session
        results = await asyncio.wait_for(
            asyncio.gather(*(client.request("tracks/x") for _ in range(count)), return_exceptions=True), 5
        )
        return client, session, results

    async def test_invalid_credentials_do_not_hang(self):
        # 以前は認証エラーで token_refresh が解除されず永久に待機していた
        client, session, results = await self.run_requests(
            {"error": "invalid_client", "error_description": "Invalid client"}, 200)
        self.assertTrue(client.disabled)
        self.assertFalse(client.token_refresh)
        self.assertEqual(session.posts, 1)
        self.assertEqual(results, [None] * 5)

    async def test_token_is_shared_between_concurrent_requests(self):
        client, session, results = await self.run_requests({"access_token": "T", "expires_in": 3600}, 200)
        self.assertEqual(session.posts, 1)
        self.assertEqual(session.gets, 5)
        self.assertEqual(results[0], {"ok": 1})

    @unittest.skipIf(os.name == "nt", "POSIX のファイル権限のみ確認する")
    async def test_cache_file_is_private(self):
        await self.run_requests({"access_token": "T", "expires_in": 3600}, 200, count=1)
        self.assertEqual(stat.S_IMODE(os.stat(self.cache_file).st_mode), 0o600)

    async def test_unauthorized_retry_is_bounded(self):
        # 以前は 401 が続くと HTTP リクエストを伴う再帰が上限なく続いた
        client, session, results = await self.run_requests({"access_token": "T", "expires_in": 3600}, 401, count=1)
        self.assertEqual(session.gets, 2)
        self.assertIsInstance(results[0], RuntimeError)


if __name__ == "__main__":
    unittest.main()
