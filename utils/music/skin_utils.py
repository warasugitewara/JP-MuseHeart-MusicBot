# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime
import itertools
from copy import deepcopy
from typing import Optional, TYPE_CHECKING, Union

import disnake

from utils.music.converters import fix_characters, time_format

if TYPE_CHECKING:
    from utils.others import CustomContext
    from utils.music.models import LavalinkPlayer

def track_title_format(
        track_title: str,
        track_author: str,
        track_url: str,
        track_duration: Union[int, float],
        data: str,
        track_number: int = 0
):

    return data. \
        replace('{track.title_25}', fix_characters(track_title, 25)). \
        replace('{track.title_42}', fix_characters(track_title, 42)). \
        replace('{track.title_58}', fix_characters(track_title, 58)). \
        replace('{track.title}', track_title). \
        replace('{track.url}', track_url). \
        replace('{track.author}', track_author). \
        replace('{track.duration}', time_format(track_duration) if track_duration else "🔴 ライブ配信"). \
        replace('{track.number}', str(track_number))


def replaces(
    txt: str, info: dict, ctx: disnake.MessageInteraction, player: LavalinkPlayer, queue_text: str, track: dict,
        guild: disnake.Guild
):

    if player:

        try:
            if not player.current.autoplay:
                requester = guild.get_member(player.current.requester)
                requester_global_name = requester.global_name
                requester_display_name = requester.display_name
                requester_mention = requester.mention
                requester_avatar = requester.display_avatar.replace(static_format="png", size=512).url
            else:
                requester_global_name = "おすすめ"
                requester_display_name = "おすすめ"
                requester_mention = "おすすめ"
                requester_avatar = guild.me.display_avatar.replace(static_format="png", size=512).url
        except Exception:
            requester_global_name = "不明..."
            requester_display_name = "不明..."
            requester_mention = f"<@{player.current.requester}>"
            requester_avatar = "https://i.ibb.co/LNpG5TM/unknown.png"

        txt = track_title_format(
            track_title=player.current.title,
            track_author=player.current.author,
            track_url=player.current.uri,
            track_duration=player.current.duration if not player.current.is_stream else 0,
            data=txt
        ). \
            replace('{track.thumb}', player.current.thumb). \
            replace('{playlist.name}', player.current.playlist_name or "プレイリストなし"). \
            replace('{playlist.url}', player.current.playlist_url or player.controller_link). \
            replace('{player.loop.mode}', '無効' if not player.loop else '現在の曲' if player.loop == "current" else "キュー"). \
            replace('{player.queue.size}', str(len(player.queue or player.queue_autoplay))). \
            replace('{player.volume}', str(player.volume)). \
            replace('{player.autoplay}', "有効" if player.autoplay else "無効"). \
            replace('{player.nightcore}', "有効" if player.nightcore else "無効"). \
            replace('{player.hint}', player.current_hint). \
            replace('{player.log.text}', player.command_log or "記録なし。"). \
            replace('{player.log.emoji}', player.command_log_emoji or ""). \
            replace('{requester.global_name}', requester_global_name). \
            replace('{requester.display_name}', requester_display_name). \
            replace('{requester.mention}', requester_mention). \
            replace('{requester.avatar}', requester_avatar). \
            replace('{guild.color}', hex(guild.me.color.value)[2:]). \
            replace('{guild.icon}', guild.icon.with_static_format("png").url if guild.icon else ""). \
            replace('{guild.name}', guild.name). \
            replace('{guild.id}', str(guild.id)). \
            replace('{queue_format}', queue_text or "キューは空です...")

    else:

        queue_max_entries = info.pop("queue_max_entries", 3) or 3

        c = ctx.bot.get_color(guild.me)

        try:
            color = c.value
        except AttributeError:
            color = c

        txt = track_title_format(
            track_title=track['title'],
            track_author=track['author'],
            track_url=track['url'],
            track_duration=track['duration'],
            data=txt
        ). \
            replace('{track.thumb}', "https://img.youtube.com/vi/2vFA0HL9kTk/mqdefault.jpg"). \
            replace('{playlist.name}', "🎵 DV 🎶"). \
            replace('{playlist.url}', "https://www.youtube.com/playlist?list=PLKlXSJdWVVAD3iztmL2vFVrwA81sRkV7n"). \
            replace('{player.loop.mode}', "現在の曲"). \
            replace('{player.queue.size}', f"{queue_max_entries}"). \
            replace('{player.volume}', "100"). \
            replace('{player.autoplay}', "有効"). \
            replace('{player.nightcore}', "有効"). \
            replace('{player.log.emoji}', "⏭️"). \
            replace('{player.log.text}', f"{ctx.author} が曲をスキップしました。"). \
            replace('{requester.global_name}', ctx.author.global_name). \
            replace('{requester.display_name}', ctx.author.display_name). \
            replace('{requester.mention}', ctx.author.mention). \
            replace('{requester.avatar}', ctx.author.display_avatar.with_static_format("png").url). \
            replace('{guild.color}', hex(color)[2:]). \
            replace('{guild.icon}', guild.icon.with_static_format("png").url if guild.icon else ""). \
            replace('{guild.name}', guild.name). \
            replace('{guild.id}', str(guild.id)). \
            replace('{queue_format}', queue_text or "(曲がありません)。")

    return txt


def skin_converter(info: dict, guild: disnake.Guild, ctx: Union[CustomContext, disnake.ModalInteraction] = None, player: Optional[LavalinkPlayer] = None) -> dict:

    info = deepcopy(info)

    try:
        if len(str(info["queue_max_entries"])) > 2:
            info["queue_max_entries"] = 7
    except Exception:
        pass

    queue_max_entries = info.pop("queue_max_entries", 7)
    if len(str(queue_max_entries)) > 2:
        queue_max_entries = 7

    track = {}
    queue_format = info.pop("queue_format", "")

    controller_enabled = info.pop("controller_enabled", True)

    if not isinstance(queue_format, str):
        queue_text = ""
    elif player:
        player.controller_mode = controller_enabled
        queue_text = "\n".join(track_title_format(
            track_title=t.title,
            track_author=t.author,
            track_url=t.uri,
            track_duration=t.duration,
            data=queue_format,
            track_number=n + 1
        ) for n, t in enumerate(itertools.islice(player.queue or player.queue_autoplay, queue_max_entries)))
    else:
        track = {
            'title': 'Sekai - Burn Me Down [NCS Release]',
            'author': "NoCopyrightSounds",
            'url': "https://www.youtube.com/watch?v=2vFA0HL9kTk",
            'duration': 215000
        }
        queue_text = "\n".join(track_title_format(
            track_title=t['title'],
            track_author=t['author'],
            track_url=t['url'],
            track_duration=t['duration'],
            data=queue_format,
            track_number=n + 1
        ) for n, t in enumerate([track] * queue_max_entries))

    try:
        if info["content"]:
            info["content"] = replaces(info["content"], info=info, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
    except KeyError:
        pass

    if embeds := info.get("embeds"):

        for d in embeds:
            try:
                d["description"] = replaces(d["description"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["footer"]["text"] = replaces(d["footer"]["text"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["footer"]["icon_url"] = replaces(d["footer"]["icon_url"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["author"]["name"] = replaces(d["author"]["name"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["author"]["url"] = replaces(d["author"]["url"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["author"]["icon_url"] = replaces(d["author"]["icon_url"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["image"]["url"] = replaces(d["image"]["url"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            try:
                d["thumbnail"]["url"] = replaces(d["thumbnail"]["url"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
            except KeyError:
                pass

            for n, f in enumerate(d.get("fields", [])):
                f["name"] = replaces(f["name"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)
                f["value"] = replaces(f["value"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild)

            try:
                d["color"] = int(replaces(d["color"], info=d, ctx=ctx, player=player, queue_text=queue_text, track=track, guild=guild), 16)
            except (KeyError, AttributeError):
                pass

        info["embeds"] = [disnake.Embed.from_dict(e) for e in embeds]

    return info


# ---------------------------------------------------------------------------
# 組み込みスキン共通のプレイヤー操作 (ボタン・メニュー)
#
# 通常プレイヤー (normal_player) と固定プレイヤー (static_player) のスキンで
# 同じボタンとメニューを組み立てていたため、ここにまとめている。
# カスタムスキンからも使える。
# ---------------------------------------------------------------------------

QUEUE_EMOJI = "<:music_queue:703761160679194734>"


def controller_options(player: LavalinkPlayer, *, static: bool = False,
                       add_favorite: bool = True) -> list[disnake.SelectOption]:
    """「その他のオプション」メニューの基本の選択肢 (状態によって増える選択肢は含まない)。"""

    from utils.others import PlayerControls

    options = [
        disnake.SelectOption(
            label="曲を追加", emoji="<:add_music:588172015760965654>",
            value=PlayerControls.add_song,
            description="曲/プレイリストをキューに追加します。"
        ),
    ]

    if add_favorite:
        options.append(
            disnake.SelectOption(
                label="お気に入りに追加", emoji="💗",
                value=PlayerControls.add_favorite,
                description="現在の曲をお気に入りに追加します。"
            )
        )

    options.extend([
        disnake.SelectOption(
            label="最初から再生", emoji="⏪",
            value=PlayerControls.seek_to_start,
            description="現在の曲を最初から再生します。"
        ),
        disnake.SelectOption(
            label=f"音量: {player.volume}%", emoji="🔊",
            value=PlayerControls.volume,
            description="音量を調整します。"
        ),
        disnake.SelectOption(
            label="シャッフル", emoji="🔀",
            value=PlayerControls.shuffle,
            description="キュー内の曲をシャッフルします。"
        ),
        disnake.SelectOption(
            label="再追加", emoji="🎶",
            value=PlayerControls.readd,
            description="再生済みの曲をキューに戻します。"
        ),
        disnake.SelectOption(
            label="リピート", emoji="🔁",
            value=PlayerControls.loop_mode,
            description="曲/キューのリピートを切り替えます。"
        ),
        disnake.SelectOption(
            label=("無効にする" if player.nightcore else "有効にする") + " nightcoreエフェクト", emoji="🇳",
            value=PlayerControls.nightcore,
            description="曲の速度と音程を上げるエフェクトです。"
        ),
        disnake.SelectOption(
            label=("無効にする" if player.autoplay else "有効にする") + " 自動再生", emoji="🔄",
            value=PlayerControls.autoplay,
            description="キューが空になったら自動で曲を追加します。" if static else
                        "キューが空になった時に自動で曲を追加します。"
        ),
        disnake.SelectOption(
            label="Last.fm scrobble", emoji="<:Lastfm:1278883704097341541>",
            value=PlayerControls.lastfm_scrobble,
            description="Last.fmアカウントへのscrobble/記録を切り替えます。" if static else
                        "Last.fmアカウントへの記録を切り替えます。"
        ),
        disnake.SelectOption(
            label=("無効にする" if player.restrict_mode else "有効にする") + " 制限モード", emoji="🔐",
            value=PlayerControls.restrict_mode,
            description="DJ/スタッフのみが制限コマンドを使用できます。"
        ),
    ])

    return options


def queue_select(queue) -> disnake.ui.StringSelect:
    """固定プレイヤーの「次の曲:」メニュー (キューの先頭25曲)。"""
    return disnake.ui.Select(
        placeholder="次の曲:",
        custom_id="musicplayer_queue_dropdown",
        min_values=0, max_values=1,
        options=[
            disnake.SelectOption(
                label=fix_characters(f"{n+1}. {t.single_title}", 47),
                description=fix_characters(f"[{time_format(t.duration) if not t.is_stream else '🔴 ライブ'}]. {t.authors_string}", 47),
                value=f"{n:02d}.{t.title[:96]}"
            ) for n, t in enumerate(itertools.islice(queue, 25))
        ]
    )


def controller_components(player: LavalinkPlayer, *, static: bool = False, add_favorite: bool = True,
                          mini_queue: bool = True) -> list:
    """組み込みスキンのボタン5つと「その他のオプション」メニュー (+ 固定プレイヤーでは「次の曲」メニュー)。

    static=False (通常プレイヤー): 歌詞・ミニキュー・自動ステータス・リクエストスレッドの選択肢を状態に応じて足す。
    static=True (固定プレイヤー): キューがあれば「次の曲」メニューを足し、歌詞・自動ステータスの選択肢を状態に応じて足す。
    mini_queue=False でミニキューの選択肢を出さない (通常プレイヤーのみ)。
    """

    from utils.music.converters import get_button_style
    from utils.others import PlayerControls

    options = controller_options(player, static=static, add_favorite=add_favorite)

    if player.current.ytid and player.node.lyric_support:
        options.append(
            disnake.SelectOption(
                label="歌詞を表示", emoji="📃",
                value=PlayerControls.lyrics,
                description="現在の曲の歌詞を取得します。"
            )
        )

    if not static and mini_queue and player.mini_queue_feature:
        options.append(
            disnake.SelectOption(
                label="ミニキュー", emoji=QUEUE_EMOJI,
                value=PlayerControls.miniqueue,
                description="プレイヤーのミニキューを切り替えます。"
            )
        )

    if isinstance(player.last_channel, disnake.VoiceChannel):
        options.append(
            disnake.SelectOption(
                label="自動ステータス", emoji="📢",
                value=PlayerControls.set_voice_status,
                description="ボイスチャンネルの自動ステータスを設定します。"
            )
        )

    if not static and not player.has_thread:
        options.append(
            disnake.SelectOption(
                label="リクエストスレッド", emoji="💬",
                value=PlayerControls.song_request_thread,
                description="曲名/リンクでリクエストできる一時スレッドを作成します。"
            )
        )

    components = [
        disnake.ui.Button(emoji="⏯️", custom_id=PlayerControls.pause_resume, style=get_button_style(player.paused)),
        disnake.ui.Button(emoji="⏮️", custom_id=PlayerControls.back),
        disnake.ui.Button(emoji="⏹️", custom_id=PlayerControls.stop),
        disnake.ui.Button(emoji="⏭️", custom_id=PlayerControls.skip),
        disnake.ui.Button(emoji=QUEUE_EMOJI, custom_id=PlayerControls.queue, disabled=not (player.queue or player.queue_autoplay)),
        disnake.ui.Select(
            placeholder="その他のオプション:",
            custom_id="musicplayer_dropdown_inter",
            min_values=0, max_values=1,
            options=options
        ),
    ]

    if static and (queue := player.queue or player.queue_autoplay):
        components.append(queue_select(queue))

    return components


def static_queue_embed(player: LavalinkPlayer, start_time: datetime.datetime, *, line_prefix: str = "-# ",
                       autoplay_line_prefix: str = "-# ", image_url: str = "") -> Optional[disnake.Embed]:
    """固定プレイヤーのキュー (無ければおすすめ曲) を先頭8曲まで並べた Embed。どちらも空なら None。

    start_time はキューの1曲目が始まる時刻 (再生中の曲が終わる時刻) で、各曲の再生予定時刻 (<t:...:R>) の起点になる。
    キューに配信が含まれると、それ以降は予定時刻の代わりに長さを表示する。
    """

    if qlenght := len(player.queue):
        tracks = player.queue
        title = f"再生キュー: {qlenght}"
        prefix = line_prefix
        added_by = lambda t: f"`✋` <@{t.requester}>"
    elif player.queue_autoplay:
        tracks = player.queue_autoplay
        title = "次のおすすめ曲:"
        prefix = autoplay_line_prefix
        added_by = lambda t: "`👍⠂おすすめ`"
    else:
        return None

    queue_txt = ""
    has_stream = False
    queue_duration = 0

    for n, t in enumerate(tracks):

        if t.is_stream:
            has_stream = True

        if n > 7:
            if has_stream:
                break
            if not t.is_stream:
                queue_duration += t.duration
            continue

        loops = f" - `リピート: {t.track_loops}`" if t.track_loops else ""

        if has_stream:
            duration = time_format(t.duration) if not t.is_stream else '🔴 ライブ'
            queue_txt += f"{prefix}`┌ {n+1})` [`{fix_characters(t.title, limit=34)}`]({t.uri})\n" \
                         f"{prefix}`└ ⏲️ {duration}`{loops} **|** {added_by(t)}\n"
        else:
            duration = f"<t:{int((start_time + datetime.timedelta(milliseconds=queue_duration)).timestamp())}:R>"
            queue_txt += f"{prefix}`┌ {n+1})` [`{fix_characters(t.title, limit=34)}`]({t.uri})\n" \
                         f"{prefix}`└ ⏲️` {duration}{loops} **|** {added_by(t)}\n"

        if not t.is_stream:
            queue_duration += t.duration

    embed_queue = disnake.Embed(title=title, color=player.bot.get_color(player.guild.me), description=f"\n{queue_txt}")

    if tracks is player.queue and not has_stream and not player.loop and not player.keep_connected \
            and not player.paused and not player.current.is_stream:
        embed_queue.description += f"\n`[ ⌛ 再生終了` <t:{int((start_time + datetime.timedelta(milliseconds=queue_duration)).timestamp())}:R> `⌛ ]`"

    embed_queue.set_image(url=image_url)

    return embed_queue
