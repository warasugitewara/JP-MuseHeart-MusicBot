import asyncio
import os
import unittest
import warnings
from unittest import mock

from utils import client


class EventLoopTest(unittest.TestCase):

    def _loop_module(self) -> str:
        loop = client.new_event_loop()
        try:
            return type(loop).__module__
        finally:
            loop.close()

    @unittest.skipIf(os.name == "nt", "uvloop は Windows に無い")
    def test_uses_uvloop_when_installed(self):
        self.assertTrue(self._loop_module().startswith("uvloop"))

    def test_falls_back_to_asyncio_without_uvloop(self):
        with mock.patch.object(client, "uvloop", None):
            self.assertTrue(self._loop_module().startswith("asyncio"))

    def test_does_not_change_global_event_loop_policy(self):
        # Python 3.14 で非推奨になったイベントループポリシーを使わない
        # (以前は import 時に uvloop.EventLoopPolicy を全体に設定していた)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            policy = asyncio.get_event_loop_policy()
        self.assertEqual(type(policy).__module__.split(".")[0], "asyncio")


if __name__ == "__main__":
    unittest.main()
