# -*- coding: utf-8 -*-
import datetime
import re
from os.path import basename

import disnake

from utils.music.converters import time_format, fix_characters
from utils.music.models import LavalinkPlayer
from utils.music.skin_utils import controller_components


class EmbedLinkSkin:

    __slots__ = ("name", "preview")

    def __init__(self):
        self.name = basename(__file__)[:-3]
        self.preview = "https://media.discordapp.net/attachments/554468640942981147/1101330475164893244/Discord_N1QhBDXtar.png"

    def setup_features(self, player: LavalinkPlayer):
        player.mini_queue_feature = False
        player.controller_mode = True
        player.auto_update = 0
        player.hint_rate = player.bot.config["HINT_RATE"]
        player.static = False

    def load(self, player: LavalinkPlayer) -> dict:

        data = {
            "content": None,
            "embeds": []
        }

        txt = ""

        if player.current_hint:
            txt += f"> -# `💡` **⠂ヒント:** `{player.current_hint}`"

        if player.current.is_stream:
            duration_txt = f"\n> -# `🔴` **⠂再生時間:** `ライブ配信`"
        else:
            duration_txt = f"\n> -# `⏰` **⠂再生時間:** `{time_format(player.current.duration)}`"

        title = f"`{fix_characters(player.current.title)}`" if not player.current.uri else f"[`{fix_characters(player.current.title, 40)}`]({player.current.uri})"

        if player.paused:
            txt += f"\n> -# ⏸️ **⠂一時停止中:** {title}{duration_txt}"

        else:
            txt += f"\n> -# ▶️ **⠂再生中:** {title}{duration_txt}"
            if not player.current.is_stream:
                txt += f" `[`<t:{int((disnake.utils.utcnow() + datetime.timedelta(milliseconds=player.current.duration - player.position)).timestamp())}:R>`]`" \
                if not player.paused else ''

        if q:=len(player.queue):
            txt += f" `[キュー: {q}]`"

        if not player.current.autoplay:
            txt += f" <@{player.current.requester}>\n"
        else:
            try:
                txt += f" [`[おすすめ曲]`](<{player.current.info['extra']['related']['uri']}>)"
            except Exception:
                txt += " `[おすすめ曲]`"

        if player.command_log:

            log = re.sub(r"\[(.+)]\(.+\)", r"\1", player.command_log.replace("`", "")) # プレビューの重複を避けるためにcommand_logからリンクを削除

            txt += f"> -# {player.command_log_emoji} **⠂最後の操作:** {log}\n"

        data["content"] = txt

        data["components"] = controller_components(player, mini_queue=False)

        return data

def load():
    return EmbedLinkSkin()