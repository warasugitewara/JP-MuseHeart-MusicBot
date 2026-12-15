# -*- coding: utf-8 -*-
"""スキン (utils/music/skins) の出力を固定の入力で再現するためのテスト用ヘルパー。

Discord や Lavalink に接続せずに、各スキンの ``load()`` が返すメッセージ
(content / embeds / components) と、スキンがプレイヤーに書き込む属性を
JSON にできる形で取り出す。リファクタリングで見た目が変わっていないことを
``tests/data/skin_snapshots.json`` との比較で確かめるのに使う。

スナップショットを意図して更新するとき (スキンの見た目を変えたとき) は:

    python -m tests.skin_harness --update
"""
from __future__ import annotations

import datetime
import glob
import importlib
import json
import os
import sys
from types import SimpleNamespace
from unittest import mock

import disnake

SNAPSHOT_PATH = os.path.join(os.path.dirname(__file__), "data", "skin_snapshots.json")

# disnake.utils.utcnow() を固定してタイムスタンプ (<t:...:R>) を再現可能にする。
FIXED_NOW = datetime.datetime(2026, 12, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)


def skin_modules() -> list[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = sorted(glob.glob(os.path.join(root, "utils", "music", "skins", "*", "*.py")))
    return [os.path.relpath(p, root)[:-3].replace(os.sep, ".") for p in paths]


class FakeTrack(SimpleNamespace):
    pass


def make_track(n: int, *, is_stream=False, autoplay=False, track_loops=0, **extra) -> FakeTrack:
    data = dict(
        title=f"Track title number {n} (feat. Someone) [Official Video]",
        single_title=f"Track title number {n}",
        author=f"Artist {n}",
        authors_string=f"Artist {n}",
        authors_md=f"[`Artist {n}`](https://example.com/artist/{n})",
        uri=f"https://example.com/track/{n}",
        search_uri=f"https://example.com/search/{n}",
        duration=(180 + n * 7) * 1000,
        is_stream=is_stream,
        requester=100000000000000000 + n,
        autoplay=autoplay,
        track_loops=track_loops,
        thumb=f"https://example.com/thumb/{n}.jpg",
        ytid=f"yt{n:09d}",
        album_name=None,
        album_url=None,
        playlist_name=None,
        playlist_url=None,
        info={"sourceName": "youtube", "extra": {}},
    )
    data.update(extra)
    return FakeTrack(**data)


class FakePlayer(SimpleNamespace):

    def __str__(self):
        return "Music Server: test-node"


def make_player(**overrides) -> FakePlayer:
    voice_channel = object.__new__(disnake.VoiceChannel)

    me = SimpleNamespace(voice=SimpleNamespace(channel=SimpleNamespace(mention="<#555>")))

    bot = SimpleNamespace(
        get_color=lambda member: disnake.Colour(0x2F3136),
        config={"HINT_RATE": 4, "IDLE_TIMEOUT": 180},
    )

    data = dict(
        bot=bot,
        guild=SimpleNamespace(me=me, id=1),
        node=SimpleNamespace(lyric_support=True, identifier="test-node"),
        current=make_track(0),
        queue=[],
        queue_autoplay=[],
        paused=False,
        position=42_000,
        volume=100,
        loop=False,
        keep_connected=False,
        nightcore=False,
        autoplay=False,
        restrict_mode=False,
        command_log="",
        command_log_emoji="",
        current_hint="",
        mini_queue_feature=False,
        mini_queue_enabled=True,
        has_thread=False,
        last_channel=voice_channel,
        static=False,
        controller_mode=False,
        auto_update=0,
        hint_rate=0,
    )
    data.update(overrides)
    return FakePlayer(**data)


def scenarios() -> dict[str, FakePlayer]:
    """スキンの分岐をなるべく通る入力の組み合わせ。"""
    queue = [make_track(i) for i in range(1, 12)]
    stream_queue = [make_track(1), make_track(2, is_stream=True), make_track(3, track_loops=2)] + \
        [make_track(i) for i in range(4, 20)]

    return {
        "basic": make_player(),
        "paused_hint": make_player(paused=True, current_hint="ヒントの文章", volume=55),
        "queue_and_log": make_player(
            queue=queue, command_log="ユーザーが曲をスキップしました", command_log_emoji="⏭️",
            loop="queue", has_thread=True, mini_queue_enabled=True,
        ),
        "stream_with_stream_queue": make_player(
            current=make_track(0, is_stream=True), queue=stream_queue, loop="current",
            keep_connected=True, nightcore=True, autoplay=True, restrict_mode=True,
        ),
        "autoplay_current": make_player(
            current=make_track(
                0, autoplay=True, album_name="An Album With A Fairly Long Name", album_url="https://example.com/album",
                playlist_name="My Playlist", playlist_url="https://example.com/pl", track_loops=3,
                info={"sourceName": "spotify", "extra": {"related": {"uri": "https://example.com/related"}}},
            ),
            queue_autoplay=[make_track(i, autoplay=True) for i in range(20, 30)],
        ),
        "no_lyrics_text_channel": make_player(
            node=SimpleNamespace(lyric_support=False, identifier="test-node"),
            current=make_track(0, ytid=""), last_channel=None, mini_queue_enabled=False,
            queue=queue[:2], paused=True,
        ),
        "queue_playing_no_voice": make_player(
            current=make_track(0, autoplay=True), queue=queue[:5],
            guild=SimpleNamespace(me=SimpleNamespace(voice=None), id=1),
        ),
        "autoplay_queue_with_stream": make_player(
            queue_autoplay=[make_track(30, autoplay=True), make_track(31, autoplay=True, is_stream=True)]
            + [make_track(i, autoplay=True) for i in range(32, 42)],
            command_log="ログ", command_log_emoji="🔊", current_hint="別のヒント",
        ),
    }


def to_jsonable(obj):
    if isinstance(obj, disnake.Embed):
        return {"__embed__": obj.to_dict()}
    if hasattr(obj, "to_component_dict"):
        return {"__component__": type(obj).__name__, "data": obj.to_component_dict()}
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    if isinstance(obj, disnake.Colour):
        return obj.value
    return repr(obj)


# スキンが setup_features / load でプレイヤーに書き込む属性。
PLAYER_ATTRS = ("mini_queue_feature", "controller_mode", "auto_update", "hint_rate", "static", "mini_queue_enabled")


def render_skin(module_name: str, player: FakePlayer) -> dict:
    skin = importlib.import_module(module_name).load()
    result = {"name": skin.name, "preview": skin.preview}

    with mock.patch("disnake.utils.utcnow", return_value=FIXED_NOW):
        skin.setup_features(player)
        result["features"] = {a: to_jsonable(getattr(player, a, None)) for a in PLAYER_ATTRS}
        data = skin.load(player)

    result["data"] = to_jsonable(data)
    result["after_load"] = {a: to_jsonable(getattr(player, a, None)) for a in PLAYER_ATTRS}
    return result


def render_all() -> dict:
    out = {}
    for module_name in skin_modules():
        for scenario_name in scenarios():
            # シナリオごとに新しいプレイヤーを作る (スキンがプレイヤーを書き換えるため)。
            player = scenarios()[scenario_name]
            out[f"{module_name}:{scenario_name}"] = render_skin(module_name, player)
    return out


def main(argv: list[str]) -> int:
    if "--update" in argv:
        os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
        rendered = render_all()
        # 差分を追いやすいよう、スキン×シナリオごとに1行で書く。
        lines = [
            f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(rendered[k], ensure_ascii=False, sort_keys=True)}"
            for k in sorted(rendered)
        ]
        with open(SNAPSHOT_PATH, "w", encoding="utf-8", newline="\n") as f:
            f.write("{\n" + ",\n".join(lines) + "\n}\n")
        print(f"更新しました: {SNAPSHOT_PATH}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
