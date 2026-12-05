# -*- coding: utf-8 -*-
import asyncio
import os
import pickle
import tempfile
import unittest
from unittest import mock

from cachetools import TTLCache

from utils.music import lastfm_tools
from utils.music.lastfm_tools import LastFM


class LastFmCacheTest(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cache_file = os.path.join(self.tmpdir.name, ".lastfm_cache")
        patcher = mock.patch.object(lastfm_tools, "cache_file", self.cache_file)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmpdir.cleanup)

    def make_client(self):
        return LastFM(api_key="key", api_secret="secret")

    def test_save_and_load(self):
        client = self.make_client()
        client.cache["artist - title"] = {"name": "title", "artist": "artist", "album": None}
        client.cache["not found"] = {}
        asyncio.run(client.scrobble_save_cache())

        self.assertFalse(os.path.exists(f"{self.cache_file}.tmp"))
        loaded = self.make_client().cache
        self.assertEqual(loaded["artist - title"]["artist"], "artist")
        self.assertEqual(loaded["not found"], {})

    def test_load_old_format(self):
        # 以前は TTLCache をそのまま pickle 化していた。
        old = TTLCache(maxsize=10000, ttl=600)
        old["q"] = {"name": "n", "artist": "a", "album": "b"}
        with open(self.cache_file, "wb") as f:
            pickle.dump(old, f)

        self.assertEqual(self.make_client().cache["q"]["album"], "b")

    def test_load_corrupted_file(self):
        with open(self.cache_file, "wb") as f:
            f.write(pickle.dumps({"q": {}})[:-3])

        with mock.patch("traceback.print_exc"):
            client = self.make_client()
        self.assertEqual(len(client.cache), 0)

    def test_concurrent_saves_are_coalesced(self):
        client = self.make_client()
        writes = []
        original = LastFM._write_cache_file

        def counting_write(data):
            writes.append(dict(data))
            original(data)

        async def run():
            tasks = []
            for i in range(5):
                client.cache[f"q{i}"] = {}
                tasks.append(asyncio.create_task(client.scrobble_save_cache()))
            await asyncio.gather(*tasks)

        with mock.patch.object(LastFM, "_write_cache_file", staticmethod(counting_write)):
            asyncio.run(run())

        # 最初の1回と、その保存中に呼ばれた分をまとめた1回だけ書き込む。
        self.assertLessEqual(len(writes), 2)
        self.assertEqual(set(writes[-1]), {f"q{i}" for i in range(5)})
        self.assertEqual(set(self.make_client().cache), {f"q{i}" for i in range(5)})

    def test_write_error_does_not_raise(self):
        client = self.make_client()
        client.cache["q"] = {}

        with mock.patch.object(LastFM, "_write_cache_file", side_effect=OSError("disk full")), \
                mock.patch("traceback.print_exc") as print_exc:
            asyncio.run(client.scrobble_save_cache())

        print_exc.assert_called_once()
        self.assertFalse(client._save_lock.locked())


if __name__ == "__main__":
    unittest.main()
