# -*- coding: utf-8 -*-
import unittest

from dotenv import dotenv_values

from config_loader import DEFAULT_CONFIG


class ExampleEnvConsistencyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.example = dotenv_values(".example.env")

    def test_source_repo_matches_default(self):
        # .env は DEFAULT_CONFIG を上書きするため、両者がずれると .example.env を
        # コピーした利用者全員が別のリポジトリを指すことになる (GPL-2 §3 のソース提示先)。
        self.assertEqual(self.example["SOURCE_REPO"], DEFAULT_CONFIG["SOURCE_REPO"])

    def test_example_keys_are_known(self):
        # .example.env にあって DEFAULT_CONFIG にないキーは、意図的なもの以外は設定ミス。
        allowed = {"TOKEN", "TEST_GUILDS_TOKEN", "PARTIALTRACK_FIRST", "UPTIME_KUMA_PUSH_URL"}
        unknown = set(self.example) - set(DEFAULT_CONFIG) - allowed
        self.assertEqual(unknown, set())


if __name__ == "__main__":
    unittest.main()
