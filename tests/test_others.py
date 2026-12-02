# -*- coding: utf-8 -*-
import unittest

from utils.client import normalize_git_url
from utils.music.local_lavalink import is_snapshot_version
from utils.others import redact_secrets

# Discord トークンと同じ形式のダミー値 (実在するトークンに見えないよう実行時に組み立てる)。
DISCORD_TOKEN = ".".join(["A" * 24, "B" * 6, "C" * 27])


class RedactSecretsTest(unittest.TestCase):

    def make_bot(self, **config):
        class Http:
            token = DISCORD_TOKEN

        class Pool:
            bots = []

        class Bot:
            http = Http()
            pool = Pool()

        Bot.config = config
        return Bot()

    def test_bot_token_and_config_secrets(self):
        bot = self.make_bot(MONGO="mongodb+srv://user:pa55word@cluster0.example.net/db",
                            LASTFM_SECRET="abcdef0123456789")
        text = f"t={DISCORD_TOKEN} m=mongodb+srv://user:pa55word@cluster0.example.net/db s=abcdef0123456789"
        result = redact_secrets(text, bot)
        self.assertNotIn(DISCORD_TOKEN, result)
        self.assertNotIn("pa55word", result)
        self.assertNotIn("abcdef0123456789", result)

    def test_patterns_without_bot(self):
        text = (f"{DISCORD_TOKEN} mongodb://a:secret@h/db "
                "https://discord.com/api/webhooks/123/AbC-def_ghi")
        result = redact_secrets(text)
        self.assertNotIn(DISCORD_TOKEN, result)
        self.assertNotIn("secret", result)
        self.assertNotIn("AbC-def_ghi", result)
        self.assertIn("https://discord.com/api/webhooks/123/", result)

    def test_short_values_are_not_replaced(self):
        bot = self.make_bot(LASTFM_KEY="ab")
        self.assertEqual(redact_secrets("about", bot), "about")

    def test_non_string(self):
        self.assertIsNone(redact_secrets(None))


class NormalizeGitUrlTest(unittest.TestCase):

    def test_cases(self):
        cases = {
            "https://github.com/a/b.git": "https://github.com/a/b",
            "https://user:ghp_secret@github.com/a/b.git": "https://github.com/a/b",
            "git@github.com:a/b.git": "https://github.com/a/b",
            "ssh://git@github.com:22/a/b.git": "https://github.com/a/b",
            "https://github.com/a/my.gitlab-mirror": "https://github.com/a/my.gitlab-mirror",
            "https://h:8443/a/b": "https://h:8443/a/b",
            "/home/user/repo": "",
            "": "",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(normalize_git_url(url), expected)


class LocalLavalinkTest(unittest.TestCase):

    def test_is_snapshot_version(self):
        self.assertFalse(is_snapshot_version("1.18.2"))
        self.assertFalse(is_snapshot_version("4.0.8"))
        self.assertTrue(is_snapshot_version("a1b2c3d"))
        self.assertTrue(is_snapshot_version("1.18.2-SNAPSHOT"))


if __name__ == "__main__":
    unittest.main()
