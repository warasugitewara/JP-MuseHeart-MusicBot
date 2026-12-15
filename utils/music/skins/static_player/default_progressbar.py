# -*- coding: utf-8 -*-
import datetime
from os.path import basename

import disnake

from utils.music.converters import fix_characters, time_format, music_source_image
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import controller_components, static_queue_embed
from utils.others import ProgressBar


class DefaultProgressbarStaticSkin:

    __slots__ = ("name", "preview")

    def __init__(self):
        self.name = basename(__file__)[:-3] + "_static"
        self.preview = "https://i.ibb.co/WtyW264/progressbar-static-skin.png"

    def setup_features(self, player: LavalinkPlayer):
        player.mini_queue_feature = False
        player.controller_mode = True
        player.auto_update = 15
        player.hint_rate = player.bot.config["HINT_RATE"]
        player.static = True

    def load(self, player: LavalinkPlayer) -> dict:

        data = {
            "content": None,
            "embeds": []
        }

        embed = disnake.Embed(color=player.bot.get_color(player.guild.me))
        embed_queue = None

        if not player.paused:
            embed.set_author(
                name="再生中:",
                icon_url=music_source_image(player.current.info["sourceName"])
            )
        else:
            embed.set_author(
                name="一時停止中:",
                icon_url="https://cdn.discordapp.com/attachments/480195401543188483/896013933197013002/pause.png"
            )

        if player.current_hint:
            embed.set_footer(text=f"💡 ヒント: {player.current_hint}")
        else:
            embed.set_footer(
                text=str(player),
                icon_url="https://i.ibb.co/QXtk5VB/neon-circle.gif"
            )

        if player.current.is_stream:
            duration = "```ansi\n🔴 \x1b[31;1m ライブ配信\x1b[0m```"
        else:

            progress = ProgressBar(
                player.position,
                player.current.duration,
                bar_count=17
            )

            duration = f"```ansi\n\x1b[34;1m[{time_format(player.position)}] {('='*progress.start)}\x1b[0m🔴️\x1b[36;1m{'-'*progress.end} " \
                       f"[{time_format(player.current.duration)}]\x1b[0m```\n"

        vc_txt = ""
        queue_img = ""

        txt = f"-# [`{player.current.single_title}`]({player.current.uri or player.current.search_uri})\n\n" \
              f"> -# 💠 **⠂アーティスト:** {player.current.authors_md}"

        if not player.current.autoplay:
            txt += f"\n> -# ✋ **⠂Pedido アーティスト:** <@{player.current.requester}>"
        else:
            try:
                mode = f" [`おすすめ`]({player.current.info['extra']['related']['uri']})"
            except Exception:
                mode = "`おすすめ`"
            txt += f"\n> -# 👍 **⠂追加方法:** {mode}"

        try:
            vc_txt = f"\n> -# *️⃣ **⠂ボイスチャンネル:** {player.guild.me.voice.channel.mention}"
        except AttributeError:
            pass

        if player.current.track_loops:
            txt += f"\n> -# 🔂 **⠂残りリピート回数:** `{player.current.track_loops}`"

        if player.loop:
            if player.loop == 'current':
                e = '🔂'
                m = '現在の曲'
            else:
                e = '🔁'
                m = 'キュー'
            txt += f"\n> -# {e} **⠂リピートモード:** `{m}`"

        if player.current.album_name:
            txt += f"\n> -# 💽 **⠂アルバム:** [`{fix_characters(player.current.album_name, limit=20)}`]({player.current.album_url})"

        if player.current.playlist_name:
            txt += f"\n> -# 📑 **⠂プレイリスト:** [`{fix_characters(player.current.playlist_name, limit=20)}`]({player.current.playlist_url})"

        if player.keep_connected:
            txt += "\n> -# ♾️ **⠂24/7モード:** `有効`"

        txt += f"{vc_txt}\n"

        if player.command_log:
            txt += f"> -# {player.command_log_emoji} **⠂最後の操作:** {player.command_log}\n"

        txt += duration

        if player.queue or player.queue_autoplay:
            embed_queue = static_queue_embed(
                player, disnake.utils.utcnow() + datetime.timedelta(milliseconds=player.current.duration - player.position), line_prefix="", image_url=queue_img
            )

        embed.description = txt
        embed.set_image(url=player.current.thumb)

        data["embeds"] = [embed_queue, embed] if embed_queue else [embed]

        data["components"] = controller_components(player, static=True)

        return data

def load():
    return DefaultProgressbarStaticSkin()






