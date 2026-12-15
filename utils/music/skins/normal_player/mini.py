# -*- coding: utf-8 -*-
import itertools
from os.path import basename

import disnake

from utils.music.converters import time_format, fix_characters, music_source_image
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import controller_components


class MiniSkin:

    __slots__ = ("name", "preview")

    def __init__(self):
        self.name = basename(__file__)[:-3]
        self.preview = "https://i.ibb.co/ZBTbdvT/mini.png"

    def setup_features(self, player: LavalinkPlayer):
        player.mini_queue_feature = True
        player.controller_mode = True
        player.auto_update = 0
        player.hint_rate = player.bot.config["HINT_RATE"]
        player.static = False

    def load(self, player: LavalinkPlayer) -> dict:

        data = {
            "content": None,
            "embeds": [],
        }

        embed_color = player.bot.get_color(player.guild.me)

        embed = disnake.Embed(
            color=embed_color,
            description=f"-# [`{player.current.single_title}`]({player.current.uri or player.current.search_uri})"
        )
        embed_queue = None
        queue_size = len(player.queue)

        if not player.paused:
            embed.set_author(
                name="再生中:",
                icon_url=music_source_image(player.current.info["sourceName"]),
            )

        else:
            embed.set_author(
                name="一時停止中:",
                icon_url="https://cdn.discordapp.com/attachments/480195401543188483/896013933197013002/pause.png"
            )

        if player.current.track_loops:
            embed.description += f" `[🔂 {player.current.track_loops}]`"

        elif player.loop:
            if player.loop == 'current':
                embed.description += ' `[🔂 現在の曲]`'
            else:
                embed.description += ' `[🔁 キュー]`'

        if not player.current.autoplay:
            embed.description += f" `[`<@{player.current.requester}>`]`"
        else:
            try:
                embed.description += f" [`[おすすめ]`]({player.current.info['extra']['related']['uri']})"
            except Exception:
                embed.description += "` [おすすめ]`"

        duration = "🔴 ライブ配信" if player.current.is_stream else \
            time_format(player.current.duration)

        embed.add_field(name="⏰ **⠂再生時間:**", value=f"```ansi\n\x1b[34;1m{duration}\x1b[0m\n```")
        embed.add_field(name="💠 **⠂アップローダー/アーティスト:**",
                        value=f"```ansi\n\x1b[34;1m{fix_characters(player.current.author, 18)}\x1b[0m\n```")

        if player.command_log:
            embed.add_field(name=f"{player.command_log_emoji} **⠂最後の操作:**",
                            value=f"{player.command_log}", inline=False)

        if queue_size:

            embed.description += f" `({queue_size})`"

            if player.mini_queue_enabled:
                embed_queue = disnake.Embed(
                    color=embed_color,
                    description="\n".join(
                        f"`{(n + 1):02}) [{time_format(t.duration) if not t.is_stream else '🔴 ライブ配信'}]` [`{fix_characters(t.title, 38)}`]({t.uri})"
                        for n, t in (enumerate(itertools.islice(player.queue, 5)))
                    )
                )
                embed_queue.set_image(url="https://cdn.discordapp.com/attachments/554468640942981147/1082887587770937455/rainbow_bar2.gif")

        embed.set_thumbnail(url=player.current.thumb)
        embed.set_image(url="https://cdn.discordapp.com/attachments/554468640942981147/1082887587770937455/rainbow_bar2.gif")

        if player.current_hint:
            embed.set_footer(text=f"💡 ヒント: {player.current_hint}")

        data["embeds"] = [embed_queue, embed] if embed_queue else [embed]

        data["components"] = controller_components(player)

        return data

def load():
    return MiniSkin()
