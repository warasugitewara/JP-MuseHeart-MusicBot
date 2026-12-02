# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest

from cachetools import TTLCache

from utils.db import LocalDatabase, DBModel, global_db_models, get_prefix


class LocalDatabaseTest(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = LocalDatabase(dir_=self.dir)

    async def get(self, id_):
        return await self.db.get_data(id_, db_name=DBModel.users, collection="global", default_model=global_db_models)

    async def save(self, id_, data):
        return await self.db.update_data(id_, data, db_name=DBModel.users, collection="global")

    async def test_read_does_not_insert(self):
        await self.get(1)
        docs = list(await self.db.query_data(DBModel.users, "global"))
        self.assertEqual(docs, [])

    async def test_read_is_cached(self):
        self.assertIs(await self.get(1), await self.get(1))

    async def test_new_record_is_saved(self):
        data = await self.get(1)
        data["custom_prefix"] = "?"
        await self.save(1, data)
        self.db.cache.clear()
        self.assertEqual((await self.get(1))["custom_prefix"], "?")

    async def test_update_does_not_duplicate(self):
        for i in range(3):
            data = await self.get(7)
            data["custom_prefix"] = str(i)
            await self.save(7, data)
            self.db.cache.clear()
        docs = list(await self.db.query_data(DBModel.users, "global"))
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["custom_prefix"], "2")

    async def test_query_data_is_json_serializable(self):
        data = await self.get(5)
        await self.save(5, data)
        docs = await self.db.query_data(DBModel.users, "global")
        self.assertIsInstance(docs, list)
        json.dumps(docs)

    async def test_version_migration(self):
        data = await self.get(3)
        data["custom_prefix"] = "x"
        await self.save(3, data)

        path = os.path.join(self.dir, "global.json")
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        for doc in raw["users"].values():
            doc["ver"] = 0.1
            doc.pop("integration_links")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f)

        self.db.cache.clear()
        migrated = await self.get(3)
        self.assertEqual(migrated["ver"], global_db_models[DBModel.users]["ver"])
        self.assertEqual(migrated["integration_links"], {})
        self.assertEqual(migrated["custom_prefix"], "x")


class GetPrefixTest(unittest.IsolatedAsyncioTestCase):

    async def test_prefix_lookups_are_cached(self):
        db = LocalDatabase(dir_=tempfile.mkdtemp())
        calls = []

        class Pool:
            user_prefix_cache = TTLCache(maxsize=10, ttl=60)
            guild_prefix_cache = {}

        class Bot:
            pool = Pool()
            config = {"DEFAULT_PREFIX": "!!"}

            class user:
                id = 999

            async def get_global_data(self, id_, db_name):
                calls.append((id_, db_name))
                return await db.get_data(id_, db_name=db_name, collection="global", default_model=global_db_models)

        class Message:
            content = "hello"

            class author:
                id = 1

            class guild:
                id = 5

        bot = Bot()
        for _ in range(5):
            prefix = await get_prefix(bot, Message)

        self.assertEqual(prefix, "!!")
        # 以前はギルドのプレフィックスを毎メッセージDBから取得していた
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
