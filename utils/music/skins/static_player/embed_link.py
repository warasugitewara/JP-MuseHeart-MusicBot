# -*- coding: utf-8 -*-
import datetime
import itertools
from os.path import basename

import disnake

from utils.music.converters import time_format, fix_characters
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import controller_components


class EmbedLinkStaticSkin:
    __slots__ = ("name", "preview")

    def __init__(self):
        self.name = basename(__file__)[:-3] + "_static"
        self.preview = "https://media.discordapp.net/attachments/554468640942981147/1101328287466274816/image.png"

    def setup_features(self, player: LavalinkPlayer):
        player.mini_queue_feature = False
        player.controller_mode = True
        player.auto_update = 0
        player.hint_rate = player.bot.config["HINT_RATE"]
        player.static = True

    def load(self, player: LavalinkPlayer) -> dict:

        txt = ""

        if player.current_hint:
            txt += f"\n> -# `💡 ヒント: {player.current_hint}`\n"

        if player.current.is_stream:
            duration_txt = f"\n> -# 🔴 **⠂再生時間:** `ライブ配信`"
        else:
            duration_txt = f"\n> -# ⏰ **⠂再生時間:** `{time_format(player.current.duration)}`"

        title = fix_characters(player.current.title) if not player.current.uri else f"[{fix_characters(player.current.title)}]({player.current.uri})"

        if player.paused:
            txt += f"\n> ### ⏸️ ⠂一時停止中: {title}\n{duration_txt}"

        else:
            txt += f"\n> ### ▶️ ⠂再生中: {title}\n{duration_txt}"
            if not player.current.is_stream and not player.paused:
                txt += f" `[`<t:{int((disnake.utils.utcnow() + datetime.timedelta(milliseconds=player.current.duration - player.position)).timestamp())}:R>`]`"

        vc_txt = ""

        if not player.current.autoplay:
            txt += f"\n> -# ✋ **⠂リクエスト:** <@{player.current.requester}>\n"
        else:
            try:
                mode = f" [`おすすめの曲`](<{player.current.info['extra']['related']['uri']}>)"
            except Exception:
                mode = "`おすすめの曲`"
            txt += f"\n> -# 👍 **⠂追加方法:** {mode}\n"

        try:
            vc_txt += f"> -# *️⃣ **⠂ボイスチャンネル:** {player.guild.me.voice.channel.mention}\n"
        except AttributeError:
            pass

        if player.current.playlist_name:
            txt += f"> -# 📑 **⠂プレイリスト:** [`{fix_characters(player.current.playlist_name) or '表示'}`](<{player.current.playlist_url}>)\n"

        if player.current.track_loops:
            txt += f"> -# 🔂 **⠂残りリピート回数:** `{player.current.track_loops}`\n"

        elif player.loop:
            if player.loop == 'current':
                txt += '> -# 🔂 **⠂リピート:** `現在の曲`\n'
            else:
                txt += '> -# 🔁 **⠂リピート:** `キュー`\n'

        txt += vc_txt

        if player.command_log:

            txt += f"> -# {player.command_log_emoji} **⠂最後の操作:** {player.command_log}\n"

        if qsize := len(player.queue):

            qtext = "> -# **再生キュー"

            if qsize  > 4:
                qtext += f" [{qsize}]:"

            qtext += "**\n" + "\n".join(
                                  f"> -# `{(n + 1)} [{time_format(t.duration) if not t.is_stream else '🔴 配信'}]` [`{fix_characters(t.title, 30)}`](<{t.uri}>)"
                                  for n, t in enumerate(
                                      itertools.islice(player.queue, 4)))

            txt = f"{qtext}\n{txt}"

        elif len(player.queue_autoplay):

            txt = "**次のおすすめ曲:**\n" + \
                              "\n".join(
                                  f"-# `{(n + 1)} [{time_format(t.duration) if not t.is_stream else '🔴 配信'}]` [`{fix_characters(t.title, 30)}`](<{t.uri}>)"
                                  for n, t in enumerate(
                                      itertools.islice(player.queue_autoplay, 4))) + f"\n{txt}"

        data = {
            "content": txt,
            "embeds": [],
            "components": controller_components(player, static=True, add_favorite=False)
        }

        return data

def load():
    return EmbedLinkStaticSkin()






