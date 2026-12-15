import unittest

from utils.music.converters import fix_characters, percentage, string_to_seconds, time_format, URL_REG, YOUTUBE_VIDEO_REG
from utils.others import chunk_list, paginator, sort_dict_recursively


class TimeFormatTest(unittest.TestCase):

    def test_clock_format(self):
        cases = {
            0: "00:00",
            999: "00:00",
            61_000: "01:01",
            3_599_000: "59:59",
            3_600_000: "1:00:00",
            36_061_000: "10:01:01",
        }
        for ms, expected in cases.items():
            with self.subTest(ms=ms):
                self.assertEqual(time_format(ms), expected)

    def test_clock_format_with_days(self):
        self.assertEqual(time_format(86_400_000), "1日")
        self.assertEqual(time_format(2 * 86_400_000 + 3_661_000), "2日 1:01:01")
        self.assertEqual(time_format(86_400_000 + 61_000), "1日 01:01")

    def test_with_names(self):
        cases = {
            0: "1秒",
            5_000: "5秒",
            65_000: "1分5秒",
            3_600_000: "1時間",
            90_061_000: "1日1時間1分1秒",
            2 * 86_400_000 + 120_000: "2日2分",
        }
        for ms, expected in cases.items():
            with self.subTest(ms=ms):
                self.assertEqual(time_format(ms, use_names=True), expected)


class StringToSecondsTest(unittest.TestCase):

    def test_formats(self):
        cases = {
            "30": 30,
            "1:30": 90,
            "1 30": 90,
            "1:02:03": 3723,
            "01:00:00": 3600,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(string_to_seconds(text), expected)

    def test_non_digits_are_ignored(self):
        self.assertEqual(string_to_seconds("1:xx:30"), 90)

    def test_invalid_returns_none(self):
        # 単位が4つ以上あると time_names の範囲外になる
        self.assertIsNone(string_to_seconds("1:2:3:4"))
        self.assertIsNone(string_to_seconds(None))


class MiscConvertersTest(unittest.TestCase):

    def test_fix_characters_limit(self):
        self.assertEqual(fix_characters("abcdef", 3), "abc...")
        self.assertEqual(fix_characters("abc", 3), "abc")
        self.assertEqual(fix_characters("abcdef"), "abcdef")

    def test_percentage(self):
        self.assertEqual(percentage(50, 200), 100)
        self.assertEqual(percentage(33, 10), 3)

    def test_url_regexes(self):
        self.assertTrue(URL_REG.match("https://example.com/a?b=c"))
        self.assertFalse(URL_REG.match("example.com"))
        m = YOUTUBE_VIDEO_REG.search("https://music.youtube.com/watch?v=abc_DEF-123&list=x")
        self.assertEqual(m.group(4), "abc_DEF-123")


class OthersHelpersTest(unittest.TestCase):

    def test_chunk_list(self):
        self.assertEqual(chunk_list([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])
        self.assertEqual(chunk_list([], 3), [])

    def test_paginator_splits_long_lines(self):
        pages = paginator("a" * 50 + "\n" + "b", max_size=23)
        self.assertEqual("".join(p.replace("\n", "") for p in pages), "a" * 50 + "b")
        for page in pages:
            self.assertLessEqual(len(page), 23)

    def test_paginator_short_text_is_one_page(self):
        self.assertEqual(paginator("x\ny"), ["x\ny"])

    def test_sort_dict_recursively(self):
        data = {"b": [3, 1, 2], "a": {"y": [{"k": 2}, {"k": 1}], "x": ["b", 1]}}
        result = sort_dict_recursively(data)
        self.assertEqual(result["b"], [1, 2, 3])
        self.assertEqual(result["a"]["y"], [{"k": 1}, {"k": 2}])
        # 型が混ざって並べ替えられないリストはそのまま
        self.assertEqual(result["a"]["x"], ["b", 1])


if __name__ == "__main__":
    unittest.main()
