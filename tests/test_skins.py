# -*- coding: utf-8 -*-
import json
import unittest

from tests import skin_harness


class SkinSnapshotTest(unittest.TestCase):
    """全スキンの出力が記録済みのスナップショットと一致することを確かめる。

    スキンの見た目を意図して変えたときは ``python -m tests.skin_harness --update``
    でスナップショットを作り直し、差分を確認してからコミットする。
    """

    @classmethod
    def setUpClass(cls):
        with open(skin_harness.SNAPSHOT_PATH, encoding="utf-8") as f:
            cls.expected = json.load(f)

    def test_all_skins_are_covered(self):
        actual_keys = {
            f"{m}:{s}" for m in skin_harness.skin_modules() for s in skin_harness.scenarios()
        }
        self.assertEqual(actual_keys, set(self.expected))

    def test_output_matches_snapshot(self):
        for module_name in skin_harness.skin_modules():
            for scenario_name in skin_harness.scenarios():
                key = f"{module_name}:{scenario_name}"
                with self.subTest(key):
                    player = skin_harness.scenarios()[scenario_name]
                    actual = json.loads(json.dumps(skin_harness.render_skin(module_name, player), ensure_ascii=False))
                    self.assertEqual(actual, self.expected[key])


if __name__ == "__main__":
    unittest.main()


class StaticQueueEmbedTest(unittest.TestCase):

    def test_scheduled_times(self):
        import datetime
        import re

        from utils.music.skin_utils import static_queue_embed

        player = skin_harness.make_player(
            queue=[skin_harness.make_track(1, duration=100_000), skin_harness.make_track(2, duration=200_000),
                   skin_harness.make_track(3, duration=300_000)],
        )
        start = skin_harness.FIXED_NOW
        embed = static_queue_embed(player, start)
        stamps = [int(x) for x in re.findall(r"<t:(\d+):R>", embed.description)]
        base = int(start.timestamp())
        # 各曲はその前の曲が終わった時刻に始まり、最後に全曲の合計で再生が終わる。
        self.assertEqual(stamps, [base, base + 100, base + 300, base + 600])

    def test_empty(self):
        from utils.music.skin_utils import static_queue_embed
        self.assertIsNone(static_queue_embed(skin_harness.make_player(), skin_harness.FIXED_NOW))
