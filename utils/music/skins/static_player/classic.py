# -*- coding: utf-8 -*-
import itertools
from os.path import basename

import disnake

from utils.music.converters import fix_characters, time_format, music_source_image
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import controller_components


class ClassicStaticSkin:

    __slots__ = ("name", "preview")

    def __init__(self):
        self.name = basename(__file__)[:-3] + "_static"
        self.preview = "https://media.discordapp.net/attachments/554468640942981147/1047187412343853146/classic_static_skin.png"

    def setup_features(self, player: LavalinkPlayer):
        player.mini_queue_feature = False
        player.controller_mode = True
        player.auto_update = 0
        player.hint_rate = player.bot.config["HINT_RATE"]
        player.static = True

    def load(self, player: LavalinkPlayer) -> dict:

        data = {
            "content": None,
            "embeds": []
        }

        embed = disnake.Embed(color=player.bot.get_color(player.guild.me), description="")

        queue_txt = ""

        embed.description = f"[**{player.current.title}**]({player.current.uri or player.current.search_uri})\n\n"
        embed.set_image(url=player.current.thumb)
        embed_top = None

        if not player.paused:
            (embed_top or embed).set_author(
                name="再生中:",
                icon_url=music_source_image(player.current.info["sourceName"])
            )
        else:
            (embed_top or embed).set_author(
                name="一時停止中:",
                icon_url="https://cdn.discordapp.com/attachments/480195401543188483/896013933197013002/pause.png"
            )

        if player.current.is_stream:
            duration = "🔴 **⠂ライブ配信**"
        else:
            duration = f"⏰ **⠂再生時間:** `{time_format(player.current.duration)}`"

        txt = f"{duration}\n" \
              f"💠 **⠂アップローダー:** `{player.current.author}`\n"

        if not player.current.autoplay:
            f"🎧 **⠂リクエスト:** <@{player.current.requester}>\n"
        else:
            try:
                mode = f" [`おすすめ`]({player.current.info['extra']['related']['uri']})"
            except Exception:
                mode = "`おすすめ`"
            txt += f"👍 **⠂追加方法:** {mode}\n"

        if player.current.playlist_name:
            txt += f"📑 **⠂プレイリスト:** [`{fix_characters(player.current.playlist_name, limit=20)}`]({player.current.playlist_url})\n"

        if qsize := len(player.queue):

            data["content"] = "**再生キュー:**\n```ansi\n" + \
                              "\n".join(f"\x1b[0;33m{(n+1):02}\x1b[0m \x1b[0;34m[{time_format(t.duration) if not t.is_stream else '🔴 配信'}]\x1b[0m \x1b[0;36m{fix_characters(t.title, 45)}\x1b[0m" for n, t in enumerate(
                                  itertools.islice(player.queue, 15)))

            if qsize > 15:
                data["content"] += f"\n\n[0;37m他[0m [0;35m{qsize}[0m [0;37m曲あります。[0m"

            data["content"] += "```"

        elif len(player.queue_autoplay):

            data["content"] = "**次のおすすめ曲:**\n```ansi\n" + \
                              "\n".join(f"\x1b[0;33m{(n+1):02}\x1b[0m \x1b[0;34m[{time_format(t.duration) if not t.is_stream else '🔴 配信'}]\x1b[0m \x1b[0;36m{fix_characters(t.title, 45)}\x1b[0m" for n, t in enumerate(
                                  itertools.islice(player.queue_autoplay, 15))) + "```"

        if player.command_log:
            txt += f"{player.command_log_emoji} **⠂最後の操作:** {player.command_log}\n"

        embed.description += txt + queue_txt

        if player.current_hint:
            embed.set_footer(text=f"💡 ヒント: {player.current_hint}")
        else:
            embed.set_footer(
                text=str(player),
                icon_url="https://i.ibb.co/QXtk5VB/neon-circle.gif"
            )

        data["embeds"] = [embed_top, embed] if embed_top else [embed]

        data["components"] = controller_components(player, static=True)

        return data

def load():
    return ClassicStaticSkin()



