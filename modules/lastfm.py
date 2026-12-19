from __future__ import annotations

import asyncio
import datetime
import traceback
from typing import TYPE_CHECKING, Optional, List

import disnake
from disnake.ext import commands
from rapidfuzz import fuzz

import wavelink
from utils.db import DBModel, scrobble_model
from utils.music.errors import GenericError
from utils.music.lastfm_tools import LastFmException
from utils.music.models import LavalinkPlayer, LavalinkTrack, exclude_tags
from utils.others import CustomContext
from utils.background_tasks import create_background_task

if TYPE_CHECKING:
    from utils.client import BotCore


def check_track_title(t: str):
    title = t.lower()
    return [tg for tg in exclude_tags if tg.lower() not in title]


SCROBBLE_FAILED_HISTORY_LIMIT = 100


class LastFMView(disnake.ui.View):

    def __init__(self, ctx, session_key: str, scrobble: bool = True):
        super().__init__(timeout=300)
        self.ctx = ctx
        self.interaction: Optional[disnake.MessageInteraction] = None
        self.session_key = ""
        self.scrobble_enabled = scrobble
        self.username = ""
        self.token = ""
        self.last_timestamp = None
        self.auth_url = None
        self.skg = None
        self.network = None
        self.clear_session = False
        self.check_loop = None
        self.error = None
        self.account_linked = False
        self.session_key = session_key
        self.cooldown_scrobble_btn = commands.CooldownMapping.from_cooldown(1, 7, commands.BucketType.user)
        self.build_components()

    def build_components(self):

        if self.session_key:

            btn1 = disnake.ui.Button(label=f"スクロブル/記録を{'無効' if self.scrobble_enabled else '有効'}にする")
            btn1.callback = self.scrobble_enable
            self.add_item(btn1)

            btn2 = disnake.ui.Button(label="Last.fmアカウントの連携を解除", style=disnake.ButtonStyle.red)
            btn2.callback = self.disconnect_account
            self.add_item(btn2)

        else:
            btn3 = disnake.ui.Button(label="Last.fmアカウントを連携")
            btn3.callback = self.send_authurl_callback
            self.add_item(btn3)

    async def check_session_loop(self):

        count = 15

        while count > 0:
            await asyncio.sleep(20)
            try:
                data = await self.ctx.bot.last_fm.get_session_key(token=self.token)
            except Exception as e:
                self.error = e
                count -= 1
                continue
            self.session_key = data["session"]["key"]
            self.username = data["session"]["name"]
            self.account_linked = True
            self.scrobble_enabled = True
            self.stop()
            return

        self.auth_url = ""
        self.token = ""
        self.stop()

    async def interaction_check(self, interaction: disnake.MessageInteraction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.send("このボタンは使用できません", ephemeral=True)
            return False
        return True

    async def scrobble_enable(self, interaction: disnake.MessageInteraction):

        if (retry_after := self.cooldown_scrobble_btn.get_bucket(interaction).update_rate_limit()):
            await interaction.send(f"**スクロブル/記録の有効/無効を切り替えるには、あと{int(retry_after)}秒お待ちください。**", ephemeral=True)
            return

        self.scrobble_enabled = not self.scrobble_enabled
        self.interaction = interaction
        await interaction.response.defer()
        user_data = await self.ctx.bot.get_global_data(interaction.author.id, db_name=DBModel.users)
        user_data["lastfm"]["scrobble"] = self.scrobble_enabled
        await self.ctx.bot.update_global_data(interaction.author.id, user_data, db_name=DBModel.users)
        self.clear_items()
        self.build_components()
        await interaction.edit_original_message(view=self)

    async def disconnect_account(self, interaction: disnake.MessageInteraction):
        self.clear_session = True
        self.session_key = ""
        self.interaction = interaction
        self.stop()

    async def send_authurl_callback(self, interaction: disnake.MessageInteraction):

        self.check_loop = self.ctx.bot.loop.create_task(self.check_session_loop())

        if not self.auth_url:
            self.token = await self.ctx.bot.last_fm.get_token()
            self.auth_url = f'https://www.last.fm/api/auth/?api_key={self.ctx.bot.last_fm.api_key}&token={self.token}'
            self.last_timestamp = int((disnake.utils.utcnow() + datetime.timedelta(minutes=5)).timestamp())

        await interaction.send(f"### [こちらをクリック](<{self.auth_url}>)してLast.fmアカウントを連携してください（ページで「allow」をクリック）\n\n"
                               f"`リンクの有効期限:` <t:{self.last_timestamp}:R> `（期限切れの場合は、もう一度ボタンをクリックしてください）`\n\n"
                               f"`注意: 「こちらをクリック」のリンクを他の人に見せたり、公開の場所に送信しないでください。"
                               f"このリンクを使用すると、あなたのLast.fmアカウントにアクセスできてしまいます。`\n\n"
                               "`アプリケーションをすでに承認している場合は、上記のメッセージが更新されて処理が"
                               "確認されるまで最大20秒お待ちください。`",
                               ephemeral=True, delete_after=300)

class LastFmCog(commands.Cog):

    emoji = "🎧"
    name = "LastFM"
    desc_prefix = f"[{emoji} {name}] | "

    def __init__(self, bot: BotCore):
        self.bot = bot

    lastfm_cd = commands.CooldownMapping.from_cooldown(1, 45, commands.BucketType.member)
    lastfm_mc = commands.MaxConcurrency(1, per=commands.BucketType.user, wait=False)

    @commands.command(hidden=True, name="lastfm", aliases=["lastfmconnect", "lfm"],
                      description="Last.fmアカウントを連携してスクロブルで楽曲を記録します。",
                      cooldown=lastfm_cd, max_concurrency=lastfm_mc)
    async def lastfm_legacy(self, ctx: CustomContext):

        await self.lastfm.callback(self=self, inter=ctx)

    @commands.slash_command(hidden=True, name="lastfm",
                      description=f"{desc_prefix}Last.fmアカウントを連携してスクロブルで楽曲を記録します。",
                      extras={"allow_private": True},
                      cooldown=lastfm_cd, max_concurrency=lastfm_mc)
    @commands.contexts(guild=True)
    async def lastfm(self, inter: disnake.ApplicationCommandInteraction):

        try:
            if not inter.permissions.embed_links:
                raise GenericError(f"**チャンネル <#{inter.channel_id}> でリンク/添付ファイルを挿入する権限がありません**")
        except AttributeError:
            pass

        cog = self.bot.get_cog("Music")

        if cog:
            await inter.response.defer(ephemeral=await cog.is_request_channel(inter, ignore_thread=True))
        else:
            await inter.response.defer(ephemeral=True)

        data = await self.bot.get_global_data(inter.author.id, db_name=DBModel.users)

        lastfm_user = None

        if current_session_key:=data["lastfm"]["sessionkey"]:
            try:
                lastfm_user = await self.bot.last_fm.user_info(current_session_key)
            except LastFmException as e:
                if e.code == 9:
                    data["lastfm"]["sessionkey"] = ""
                    data["lastfm"]["username"] = ""
                    current_session_key = ""
                    await self.bot.update_global_data(inter.author.id, data, db_name=DBModel.users)
                else:
                    raise e

        else:
            data["lastfm"]["sessionkey"] = ""
            data["lastfm"]["username"] = ""
            current_session_key = ""
            await self.bot.update_global_data(inter.author.id, data, db_name=DBModel.users)

        embed_color = self.bot.get_color()

        if lastfm_user:

            name = lastfm_user['realname'] or lastfm_user['name']

            txt = f"> `👤` **⠂ユーザー:** [`{name}`](<{lastfm_user['url']}>)\n" \
                  f"> `⏰` **⠂アカウント作成日:** <t:{lastfm_user['registered']['#text']}:f>\n"

            if lastfm_user['country']:
                txt += f"> `🌎` **⠂国:** `{lastfm_user['country']}`\n"

            if playcount := lastfm_user['playcount']:
                txt += f"> `🔊` **⠂総再生曲数:** [`{int(playcount):,}`](<https://www.last.fm/user/{lastfm_user['name']}/library>)\n"

            if playlists := lastfm_user['playlists'] != "0":
                txt += f"> `📄` **⠂公開プレイリスト:** [`{int(playlists):,}`](<https://www.last.fm/user/{lastfm_user['name']}/playlists>)\n"

            try:
                slashcmd = "</play:" + str(self.bot.get_global_command_named("play",
                                                                              cmd_type=disnake.ApplicationCommandType.chat_input).id) + ">"
            except AttributeError:
                slashcmd = "/play"

            txt += f"\n`ボイスチャンネルで` {slashcmd} `コマンドを使って音楽を聴くと、Last.fmアカウントに" \
                    f"記録されます`\n"

            embeds = [disnake.Embed(
                description=txt, color=self.bot.get_color()
            ).set_thumbnail(url=lastfm_user['image'][-1]["#text"][:-4] + ".gif").set_author(
                name="Last.fm: 連携済みアカウント情報",
                icon_url="https://www.last.fm/static/images/lastfm_avatar_twitter.52a5d69a85ac.png")]

            try:
                top_tracks = await self.bot.last_fm.user_top_tracks(data["lastfm"]["username"], limit=3)

                if top_tracks:

                    embed = disnake.Embed(
                        description="\n".join(f"> ` {n+1}位 ` [`{t['name']}`]({t['url']}) `アーティスト:` [`{t['artist']['name']}`]({t['artist']['url']}) `(x{int(t['playcount']):,})`" for n, t in enumerate(top_tracks)),
                        color=embed_color).set_author(name=f"トップ3: 最も再生した楽曲（全{int(lastfm_user['track_count']):,}曲中）:",
                        icon_url="https://i.ibb.co/Hhcwdf9/muse-heart-disc.jpg",
                        url=f"https://www.last.fm/user/{lastfm_user['name']}/library")

                    if thumb:=top_tracks[0]['image'][-1]["#text"]:

                        if thumb.endswith("2a96cbd8b46e442fc41c2b86b821562f.png"):
                            t = top_tracks[0]
                            kw = {"track": t['name'], 'artist': t['artist']['name']}

                            try:
                                album = t['album']['#text']
                            except KeyError:
                                album = None

                            if album:
                                kw["album"] = album
                            r = await self.deezer_search(**kw)

                            for i in r:
                                if album and i['album']['title'] != album:
                                    continue
                                thumb = i['album']['cover_big']
                                break

                        embed.set_thumbnail(url=thumb)

                    embeds.append(embed)

                top_artists = await self.bot.last_fm.user_top_artists(data["lastfm"]["username"], limit=3)

                if top_artists:

                    embed = disnake.Embed(
                        description="\n".join(f"> ` {n+1}位 ` [`{t['name']}`]({t['url']}) `(x{int(t['playcount']):,})`" for n, t in enumerate(top_artists)),
                        color=embed_color).set_author(name=f"トップ3: 最も再生したアーティスト（全{int(lastfm_user['artist_count']):,}組中）:",
                        icon_url="https://i.ibb.co/8KQzkyy/muse-heart-artist-icon.jpg",
                        url=f"https://www.last.fm/user/{lastfm_user['name']}/library/artists")

                    if thumb:=top_artists[0]['image'][-1]["#text"]:

                        if thumb.endswith("2a96cbd8b46e442fc41c2b86b821562f.png"):
                            t = top_artists[0]
                            r = await self.deezer_search(**{'artist': t['name']})

                            for i in r:
                                if i['artist']['name'].lower() == t['name'].lower():
                                    thumb = i['artist']['picture_big']
                                    break

                        embed.set_thumbnail(url=thumb)

                    embeds.append(embed)

                top_albuns = await self.bot.last_fm.user_top_albums(data["lastfm"]["username"], limit=3)

                if top_albuns:

                    embed = disnake.Embed(
                        description="\n".join(f"> ` {n+1}位 ` [`{b['name']}`]({b['url']}) `アーティスト:` [`{b['artist']['name']}`]({b['artist']['url']}) `(x{int(b['playcount']):,})`" for n, b in enumerate(top_albuns)),
                        color=embed_color).set_author(name=f"トップ3: 最も再生したアルバム（全{int(lastfm_user['album_count']):,}枚中）:",
                        icon_url="https://i.ibb.co/s6TQK5D/muse-heart-disc-album.jpg",
                        url=f"https://www.last.fm/user/{lastfm_user['name']}/library/albums")

                    if thumb:=top_albuns[0]['image'][-1]["#text"]:

                        if thumb.endswith("2a96cbd8b46e442fc41c2b86b821562f.png"):
                            t = top_albuns[0]
                            r = await self.deezer_search(**{"album": t['album']['#text'], 'artist': t['artist']['name']})

                            for i in r:
                                if t['album']['#text'].lower() == i['album']['title'].lower():
                                    thumb = i['album']['cover_big']
                                    break

                        embed.set_thumbnail(url=thumb)

                    embeds.append(embed)
            except Exception:
                traceback.print_exc()


        else:
            embeds = [disnake.Embed(
                description="**[Last.fm](<https://www.last.fm/home>)のアカウントを連携（または作成）すると、"
                            "ここで聴いたすべての楽曲がLast.fmプロフィールに記録されます。楽曲/アーティスト/アルバムの"
                            "おすすめを受け取ったり、聴いた音楽の統計情報を確認したり、プラットフォームの素晴らしい"
                            "コミュニティにアクセスできます。**",
                color=embed_color
            ).set_thumbnail(url="https://www.last.fm/static/images/lastfm_avatar_twitter.52a5d69a85ac.png")]

        view = LastFMView(inter, session_key=current_session_key, scrobble=data["lastfm"]["scrobble"])

        if isinstance(inter, CustomContext):
            msg = await inter.send(embeds=embeds, view=view)
            inter.store_message = msg
        else:
            msg = None
            await inter.edit_original_message(embeds=embeds, view=view)

        await view.wait()

        for c in view.children:
            c.disabled = True

        if not view.session_key and not view.clear_session:

            if view.error:
                raise view.error

            embeds[-1].set_footer(
                text="このメッセージの操作時間が終了しました。",
                icon_url="https://i.ibb.co/gb0cZQw/warning.png",
            )

            if msg:
                await msg.edit(embeds=embeds, view=view)
            else:
                await inter.edit_original_message(embeds=embeds, view=view)

            return

        newdata = {"scrobble": view.scrobble_enabled, "sessionkey": view.session_key, "username": view.username or data["lastfm"]["username"]}
        data["lastfm"].update(newdata)
        await self.bot.update_global_data(inter.author.id, data=data, db_name=DBModel.users)

        self.bot.pool.lastfm_sessions[inter.author.id] = newdata

        embeds[0].clear_fields()

        if view.interaction:
            func = view.interaction.response.edit_message
        elif msg:
            func = msg.edit
        else:
            func = inter.edit_original_message

        if view.session_key:

            for c in view.children:
                c.disabled = True

            if not view.account_linked:
                if msg and isinstance(inter, CustomContext):
                    await msg.edit(view=view)
                elif (inter:=view.interaction or inter):
                    await inter.edit_original_message(view=view)
                return

            embeds[0].description += f"\n### アカウント [{view.username}](<https://www.last.fm/user/{view.username}>) が" \
                                 "正常に連携されました！\n\n`これからボイスチャンネルで音楽を聴くと、" \
                                "自動的にLast.fmアカウントに記録されます`"

            await func(embeds=embeds, view=view, content=None)

            for b in self.bot.pool.get_all_bots():
                for p in b.music.players.values():
                    try:
                        if inter.guild_id == p.guild_id and inter.author.id in p.last_channel.voice_states:
                            create_background_task(self.bot.loop, self.update_np(player=p))
                            return
                    except AttributeError:
                        continue

        else:
            embeds[-1].set_footer(
                text="アカウントの連携が正常に解除されました！",
                icon_url="https://i.ibb.co/xLFhCd2/confirm.png",
            )
            await func(embeds=embeds, view=view, content=None)

    @commands.Cog.listener("on_voice_state_update")
    async def connect_vc_update(self, member: disnake.Member, before: disnake.VoiceState, after: disnake.VoiceState):

        if member.bot or not after.channel or before.channel == after.channel:
            return

        try:
            player: LavalinkPlayer = self.bot.music.players[member.guild.id]
        except KeyError:
            return

        if player.last_channel != after.channel:
            return

        if not player.guild.me.voice:
            return

        try:
            if not player.current or member not in player.last_channel.members:
                return
        except AttributeError:
            return

        try:
            fm_user = player.lastfm_users[member.id]
        except KeyError:
            pass
        else:
            if fm_user["last_url"] == player.current.uri and fm_user["last_timestamp"] and datetime.datetime.utcnow() < fm_user["last_timestamp"]:
                return

        await self.startscrooble(player=player, track=player.current or player.last_track, users=[member])

    @commands.Cog.listener('on_wavelink_track_start')
    async def update_np(self, player: LavalinkPlayer):
        await self.startscrooble(player, track=player.current or player.last_track, update_np=True)

    async def save_scrobble(self, query: str, track: LavalinkTrack, users: List[disnake.Member]):

        for u in users:

            data = await self.bot.pool.local_database.get_data(u.id, collection="scrobbles", db_name=DBModel.users,
                                                               default_model=scrobble_model)
            data["tracks"].append(
                {
                    "query": query,
                    "duration": track.duration,
                }
            )
            # 以前は上限がなく、Last.fm に記録できなかった曲がユーザーごとに無制限に
            # 溜まり続けていた (この一覧はどこからも読まれていない)。TinyDB は保存の
            # たびにファイル全体を書き直すため、肥大化はそのまま保存の遅さにつながり、
            # 不要な聴取履歴を保持し続けることにもなるため、直近の分だけ残す。
            del data["tracks"][:-SCROBBLE_FAILED_HISTORY_LIMIT]
            await self.bot.pool.local_database.update_data(u.id, data, collection="scrobbles", db_name=DBModel.users,
                                                           default_model=scrobble_model)

    @commands.Cog.listener('on_wavelink_track_end')
    async def startscrooble(self, player: LavalinkPlayer, track: LavalinkTrack, reason: str = None, update_np=False, users=None):

        if not track or track.is_stream or track.duration > 480000 or track.info["sourceName"] in ("local", "http"):
            return

        if not update_np:

            if reason != "FINISHED":
                return

            if track.duration < 20000:
                return

            if (disnake.utils.utcnow() - player.start_time).total_seconds() < ((track.duration * 0.75) / 1000):
                return

        counter = 3

        while counter > 0:
            if not player.guild.me.voice:
                await asyncio.sleep(2)
                continue
            break

        if not player.guild.me.voice:
            return

        if not users:
            users = [u for u in player.last_channel.members if not u.bot]

            if not users:
                return

        users_fminfo = []

        for u in users:

            try:
                fminfo = self.bot.pool.lastfm_sessions[u.id]
            except KeyError:
                user_data = await self.bot.get_global_data(u.id, db_name=DBModel.users)
                fminfo = user_data["lastfm"]
                self.bot.pool.lastfm_sessions[u.id] = fminfo

            if fminfo["scrobble"] is False or not fminfo["sessionkey"]:
                continue

            fminfo["user_id"] = u.id

            users_fminfo.append(fminfo)

        if not users_fminfo:
            return

        if not (album := track.album_name) and track.info["sourceName"] in ("youtube", "soundcloud"):

            if track.ytid and track.author.endswith(" - topic") and not track.author.endswith("Release - topic") and not track.title.startswith(track.author[:-8]):
                name = track.title
                artist = track.author[:-8]
                album = name

            else:
                track_query = track.title.lower() if len(track.title) > 12 else f"{track.author} - {track.title}".lower()

                if (fmdata := self.bot.last_fm.cache.get(track_query)) is None:

                    result = None

                    def filter_result(result):
                        if not [t for t in exclude_tags if t.lower() in track.title]:
                            result_ = [t for t in result if fuzz.token_sort_ratio(f"{t.authors_string.lower()} - {t.single_title.lower()}", track.title.lower()) > 70 and check_track_title(t.title)]
                        else:
                            result_ = [t for t in result if fuzz.token_sort_ratio(f"{t.authors_string.lower()} - {t.single_title.lower()}", track.title.lower()) > 70]

                        return result_

                    try:
                        result = filter_result(await player.bot.spotify.get_tracks(
                            query=f"{track.author} - {track.title}" if len(track.title) < 11 else track.title,
                            requester=self.bot.user.id, bot=self.bot, check_title=False
                        ))
                    except Exception:
                        traceback.print_exc()

                    if not result:
                        try:
                            result = filter_result(await player.bot.deezer.get_tracks(
                                url=f"{track.author} - {track.title}" if len(track.title) < 11 else track.title,
                                requester=self.bot.user.id, check_title=False
                            ))
                        except Exception:
                            traceback.print_exc()

                    if not result:
                        if self.bot.config["USE_YTM_TRACKINFO_SCROBBLE"]:
                            try:
                                result = filter_result(await player.node.get_tracks(f"ytmsearch:{track_query}", track_cls=LavalinkTrack))
                            except Exception as e:
                                if not isinstance(e, wavelink.TrackNotFound):
                                    traceback.print_exc()

                    if not result:
                        print(f"⚠️ - Last.FM Scrobble - 楽曲の検索結果がありません: {track_query}")
                        self.bot.last_fm.cache[track_query] = {}
                        await self.bot.last_fm.scrobble_save_cache()
                        await self.save_scrobble(query=track_query, track=track, users=users)
                        return

                    result = result[0]

                    fmdata = {
                        "name": result.single_title,
                        "artist": result.author,
                        "album": result.album_name,
                    }

                    self.bot.last_fm.cache[track_query] = fmdata
                    await self.bot.last_fm.scrobble_save_cache()

                if not fmdata:
                    print(f"⚠️ - Last.FM Scrobble - スキップしました: {track_query}")
                    await self.save_scrobble(query=track_query, track=track, users=users)
                    return

                name = fmdata["name"]
                artist = fmdata["artist"]
                album = fmdata["album"] or name

                artist = artist.split(",")[0]

        else:
            artist = track.author.split(",")[0]
            name = track.single_title

        duration = int(track.duration / 1000)

        if not album and not track.autoplay and track.info["sourceName"] in ("spotify", "deezer", "applemusic", "tidal"):
            album = track.single_title

        for fminfo in users_fminfo:

            try:
                kwargs = {
                    "artist": artist, "track": name, "album": album, "duration": duration,
                    "session_key": fminfo["sessionkey"],
                }
                if update_np:
                    await self.bot.last_fm.update_nowplaying(**kwargs)
                else:
                    if track.requester != fminfo["user_id"]:
                        kwargs["chosen_by_user"] = False
                    await self.bot.last_fm.track_scrobble(**kwargs)
            except Exception as e:
                if isinstance(e, LastFmException):
                    print(f"last.fm failed! user: {fminfo['user_id']} - code: {e.code} - message: {e.message}")
                    if e.code == 9:
                        user_data = await self.bot.get_global_data(fminfo["user_id"], db_name=DBModel.users)
                        user_data["lastfm"]["sessionkey"] = ""
                        await self.bot.update_global_data(fminfo["user_id"], user_data, db_name=DBModel.users)
                        try:
                            del self.bot.pool.lastfm_sessions[fminfo["user_id"]]
                        except KeyError:
                            pass
                        try:
                            del player.lastfm_users[fminfo["user_id"]]
                        except KeyError:
                            pass
                        continue
                traceback.print_exc()
                continue

            player.lastfm_users[fminfo["user_id"]] = {
                "last_url": track.url,
                "last_timestamp": datetime.datetime.utcnow() + datetime.timedelta(seconds=duration)
            }

    async def deezer_search(self, **kwargs):

        query = " ".join(f'{k}:"{v}"' for k,v in kwargs.items())

        if not query:
            return

        base_url = 'https://api.deezer.com/search'
        params = {'q': query, 'strict': 'on'}

        async with self.bot.session.get(base_url, params=params) as response:
            if response.status == 200:
                data = await response.json()
                return data['data']
            else:
                response.raise_for_status()


def setup(bot):
    if not bot.pool.config["LASTFM_KEY"] or not bot.pool.config["LASTFM_SECRET"]:
        print(("="*48) + "\n⚠️ - LASTFM_KEYとLASTFM_SECRETが設定されていないため、Last.FM機能は無効になります")
        return
    bot.add_cog(LastFmCog(bot))
