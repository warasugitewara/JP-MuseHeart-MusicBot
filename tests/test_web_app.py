# -*- coding: utf-8 -*-
import json
import unittest

import aiohttp
import tornado.httpserver
import tornado.testing
import tornado.web

import web_app
from web_app import IndexHandler, WebSocketHandler, get_rpc_bot_secret


class FakePool:
    failed_bots = {"BOT_X": "<script>alert(1)</script>"}
    bots = []
    commit = ""
    remote_git_url = ""
    config = {"DEFAULT_PREFIX": "<b>!!", "ENABLE_RPC_AUTH": False}


class RPCServerTest(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        web_app.users_ws.clear()
        web_app.bots_ws.clear()
        self.config = {"ENABLE_RPC_AUTH": False}
        app = tornado.web.Application([
            (r'/', IndexHandler, {'pool': FakePool(), 'message': '', 'config': self.config}),
            (r'/ws', WebSocketHandler, {'config': self.config}),
        ])
        sock, port = tornado.testing.bind_unused_port()
        self.server = tornado.httpserver.HTTPServer(app)
        self.server.add_sockets([sock])
        self.base = f"127.0.0.1:{port}"
        self.session = aiohttp.ClientSession()

    async def asyncTearDown(self):
        await self.session.close()
        self.server.stop()

    async def connect(self, payload):
        ws = await self.session.ws_connect(f"ws://{self.base}/ws")
        await ws.send_json(payload)
        return ws

    async def receive_json(self, ws):
        return json.loads((await ws.receive(timeout=3)).data)

    async def test_index_escapes_html(self):
        async with self.session.get(f"http://{self.base}/") as r:
            html = await r.text()
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;b&gt;!!", html)

    async def test_invalid_frame_is_rejected(self):
        ws = await self.session.ws_connect(f"ws://{self.base}/ws")
        await ws.send_str("not json")
        self.assertEqual((await self.receive_json(ws))["op"], "disconnect")
        await ws.close()

    async def test_bot_without_secret_is_rejected(self):
        ws = await self.connect({"user_ids": [1], "bot": True})
        self.assertEqual((await self.receive_json(ws))["op"], "disconnect")
        self.assertEqual(web_app.bots_ws, [])
        await ws.close()

    async def test_session_takeover_and_spoofing(self):
        bot = await self.connect({"user_ids": [999], "bot": True, "auth_enabled": False,
                                  "bot_secret": get_rpc_bot_secret(self.config)})
        user = await self.connect({"user_ids": [42], "version": "2.7.0", "token": "a" * 50})
        self.assertIn("user_ids", await self.receive_json(bot))

        attacker = await self.connect({"user_ids": [42], "version": "2.7.0", "token": "b" * 50})
        self.assertEqual((await self.receive_json(attacker))["op"], "disconnect")

        # 未認証の接続からユーザーへのなりすまし配信は届かない
        evil = await self.session.ws_connect(f"ws://{self.base}/ws")
        await evil.send_json({"bot_id": 1, "user": 42, "track": {"title": "spoof"}})
        await bot.send_json({"bot_id": 999, "user": 42, "track": {"title": "real"}, "auth_enabled": False})
        self.assertEqual((await self.receive_json(user))["track"], {"title": "real"})

        for ws in (bot, user, attacker, evil):
            await ws.close()


if __name__ == "__main__":
    unittest.main()
