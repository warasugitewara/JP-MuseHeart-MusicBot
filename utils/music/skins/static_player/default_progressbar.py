# -*- coding: utf-8 -*-
import datetime
from os.path import basename

import disnake

from utils.music.converters import fix_characters
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import (
    autoplay_mode_md, controller_components, loop_mode_label, progressbar_text, set_hint_footer, set_playing_author,
    static_queue_embed,
)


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

        set_playing_author(embed, player)
        set_hint_footer(embed, player)

        duration = progressbar_text(player, bar_count=17)

        vc_txt = ""
        queue_img = ""

        txt = f"-# [`{player.current.single_title}`]({player.current.uri or player.current.search_uri})\n\n" \
              f"> -# 💠 **⠂アーティスト:** {player.current.authors_md}"

        if not player.current.autoplay:
            txt += f"\n> -# ✋ **⠂Pedido アーティスト:** <@{player.current.requester}>"
        else:
            mode = autoplay_mode_md(player)
            txt += f"\n> -# 👍 **⠂追加方法:** {mode}"

        try:
            vc_txt = f"\n> -# *️⃣ **⠂ボイスチャンネル:** {player.guild.me.voice.channel.mention}"
        except AttributeError:
            pass

        if player.current.track_loops:
            txt += f"\n> -# 🔂 **⠂残りリピート回数:** `{player.current.track_loops}`"

        if player.loop:
            e, m = loop_mode_label(player)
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






