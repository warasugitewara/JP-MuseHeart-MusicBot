# -*- coding: utf-8 -*-
from __future__ import annotations

import asyncio
import base64
import json
import os.path
import re
import time
import traceback
from contextlib import suppress
from tempfile import gettempdir
from typing import Optional, TYPE_CHECKING, Union
from urllib.parse import quote

from aiohttp import ClientSession, ClientTimeout
from rapidfuzz import fuzz

from utils.music.converters import fix_characters, URL_REG
from utils.music.errors import GenericError
from utils.music.models import LavalinkTrack, LavalinkPlaylist
from utils.music.track_encoder import encode_track

if TYPE_CHECKING:
    from utils.client import BotCore

spotify_regex = re.compile("https://open.spotify.com?.+(album|playlist|artist|track)/([a-zA-Z0-9]+)")
spotify_link_regex = re.compile(r"(?i)https?:\/\/spotify\.link\/?(?P<id>[a-zA-Z0-9]+)")
spotify_regex_w_user = re.compile("https://open.spotify.com?.+(album|playlist|artist|track|user)/([a-zA-Z0-9]+)")

spotify_cache_file = os.path.join(gettempdir(), ".spotify_cache.json")


class SpotifyClient:

    def __init__(self, client_id: Optional[str] = None, client_secret: Optional[str] = None, playlist_extra_page_limit: int = 0):

        if not client_id:
            raise Exception(
                "SpotifyのCLIENT_IDが指定されていません。"
            )

        if not client_secret:
            raise Exception(
                "SpotifyのCLIENT_SECRETが指定されていません。"
            )

        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = "https://api.spotify.com/v1"
        self.spotify_cache = {}
        self.disabled = False
        self.type = "api"
        self.token_refresh = False
        self._token_lock = asyncio.Lock()
        self._session: Optional[ClientSession] = None
        self.playlist_extra_page_limit = playlist_extra_page_limit

        try:
            with open(spotify_cache_file) as f:
                self.spotify_cache = json.load(f)
        except FileNotFoundError:
            pass

    async def get_session(self) -> ClientSession:
        # 以前はリクエストごとに ClientSession を作り直しており、プレイリスト展開の
        # ように短時間に何度も呼ぶ経路で毎回 TCP/TLS 接続をやり直していた。
        if self._session is None or self._session.closed:
            self._session = ClientSession(timeout=ClientTimeout(total=30))
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def request(self, path: str, params: dict = None, _retry_auth: bool = True):

        if self.disabled:
            return

        access_token = await self.get_valid_access_token()

        if self.disabled or not access_token:
            return

        headers = {'Authorization': f'Bearer {access_token}'}

        session = await self.get_session()

        async with session.get(f"{self.base_url}/{path}", headers=headers, params=params) as response:
            if response.status == 200:
                return await response.json()
            elif response.status == 401:
                # 再取得したトークンでも401になる場合 (権限不足など) に、HTTPリクエストを
                # 伴う再帰が RecursionError まで続かないよう、再試行は1回までにする。
                if not _retry_auth:
                    response.raise_for_status()
                await self.get_access_token(force=True)
                return await self.request(path=path, params=params, _retry_auth=False)
            elif response.status == 404:
                raise GenericError("**指定されたリンクの結果が見つかりませんでした（リンクが正しいか、コンテンツが非公開または削除されていないか確認してください）。**\n\n"
                                   f"{str(response.url).replace('api.', 'open.').replace('/v1/', '/').replace('s/', '/')}")
            elif response.status == 429:
                self.disabled = True
                print(f"⚠️ - Spotify: レート制限(429)により内部サポートを無効化しました。")
                return
            else:
                response.raise_for_status()

    async def get_track_info(self, track_id: str):
        return await self.request(path=f'tracks/{track_id}')

    async def get_album_info(self, album_id: str):
        return await self.request(path=f'albums/{album_id}')

    async def get_artist_top(self, artist_id: str):
        return await self.request(path=f'artists/{artist_id}/top-tracks')

    async def get_playlist_info(self, playlist_id: str):

        result = await self.request(path=f"playlists/{playlist_id}")

        if len(result["tracks"]["items"]) == 100 and self.playlist_extra_page_limit > 0:

            offset = 101
            page_count = 0

            while True:
                try:
                    result_extra = await self.request(path=f"playlists/{playlist_id}/tracks?offset={offset}&limit=100")
                except:
                    traceback.print_exc()
                    break
                else:
                    result["tracks"]["items"].extend(result_extra["items"])
                    if result_extra["next"] and page_count <= self.playlist_extra_page_limit:
                        offset += 100
                        page_count += 1
                        continue
                    break

        return result

    async def get_user_info(self, user_id: str):
        return await self.request(path=f"users/{user_id}")

    async def get_user_playlists(self, user_id: str):
        return await self.request(path=f"users/{user_id}/playlists")

    async def get_recommendations(self, seed_tracks: Union[list, str], limit=10):
        if isinstance(seed_tracks, str):
            track_ids = seed_tracks
        else:
            track_ids = ",".join(seed_tracks)

        return await self.request(path='recommendations', params={
            'seed_tracks': track_ids, 'limit': limit
        })

    async def track_search(self, query: str):
        return await self.request(path='search', params = {
        'q': quote(query), 'type': 'track', 'limit': 10
        })

    async def get_access_token(self, force: bool = False):

        if self._token_lock.locked():
            # 他のタスクが取得中なら、その完了を待って結果を共有する。
            async with self._token_lock:
                return

        async with self._token_lock:

            if not force and self.spotify_cache.get("access_token") and time.time() < self.spotify_cache.get("expires_at", 0):
                return

            self.token_refresh = True

            # 以前は認証エラー時に client_id を消して自身を再帰呼び出ししていたが、
            # 再帰側は token_refresh=True のまま待ち続け、解除する経路がなかったため
            # Spotify を使う全コマンドが永久に応答しなくなっていた。
            # try/finally で必ず解除し、エラー時は Spotify の内部サポートを無効化する。
            try:
                token_url = 'https://accounts.spotify.com/api/token'

                headers = {
                    'Authorization': 'Basic ' + base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
                }

                data = {
                    'grant_type': 'client_credentials'
                }

                session = await self.get_session()

                async with session.post(token_url, headers=headers, data=data) as response:
                    data = await response.json(content_type=None)

                if data.get("error"):
                    print(f"⚠️ - Spotify: アクセストークンの取得に失敗したため、内部サポートを無効化しました: "
                          f"{data.get('error_description') or data['error']}\n"
                          "SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET が正しいか確認してください。")
                    self.disabled = True
                    return

                self.spotify_cache = data

                self.type = "api"

                self.spotify_cache["type"] = "api"

                self.spotify_cache["expires_at"] = time.time() + self.spotify_cache["expires_in"]

                print("🎶 - Spotifyのアクセストークンを公式API経由で正常に取得しました。")

            finally:
                self.token_refresh = False

            # 保存先は gettempdir() で、Linuxでは /tmp (1777)。既定のumask 022 で作ると
            # アクセストークンが同一ホストの他ユーザーから読み取れるため、作成時点から 0o600 にする。
            def save_cache():
                fd = os.open(spotify_cache_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    json.dump(self.spotify_cache, f)
                with suppress(OSError):
                    os.chmod(spotify_cache_file, 0o600)

            try:
                await asyncio.get_running_loop().run_in_executor(None, save_cache)
            except OSError:
                traceback.print_exc()

    async def get_valid_access_token(self):
        if not self.spotify_cache.get("access_token") or time.time() >= self.spotify_cache.get("expires_at", 0):
            await self.get_access_token()
        return self.spotify_cache.get("access_token")

    async def get_tracks(self, bot: BotCore, requester: int, query: str, search: bool = True, check_title: float = None):

        if spotify_link_regex.match(query):
            async with bot.session.get(query, allow_redirects=False) as r:
                if 'location' not in r.headers:
                    raise GenericError("**指定されたリンクの結果を取得できませんでした...**")
                query = str(r.headers["location"])

        if not (matches := spotify_regex.match(query)) and not self.disabled:

            if URL_REG.match(query) or not search:
                return

            r = await self.track_search(query=query)

            tracks = []

            try:
                tracks_result = r['tracks']['items']
            except KeyError:
                pass
            else:
                for result in tracks_result:

                    trackinfo = {
                        'title': result["name"],
                        'author': result["artists"][0]["name"] or "Unknown Artist",
                        'length': result["duration_ms"],
                        'identifier': result["id"],
                        'isStream': False,
                        'uri': result["external_urls"]["spotify"],
                        'sourceName': 'spotify',
                        'position': 0,
                        'artworkUrl': result["album"]["images"][0]["url"],
                    }

                    try:
                        trackinfo["isrc"] = result["external_ids"]["isrc"]
                    except KeyError:
                        pass

                    t = LavalinkTrack(id_=encode_track(trackinfo)[1], info=trackinfo, requester=requester)

                    t.info["extra"]["authors"] = [fix_characters(i['name']) for i in result['artists'] if f"feat. {i['name'].lower()}"
                                                  not in result['name'].lower()]

                    if check_title and fuzz.token_sort_ratio(query.lower(), f"{t.authors_string} - {t.single_title}".lower()) < check_title:
                        continue

                    try:
                        t.info["isrc"] = result["external_ids"]["isrc"]
                    except KeyError:
                        pass

                    t.info["extra"]["authors_md"] = ", ".join(f"[`{a['name']}`]({a['external_urls']['spotify']})" for a in result["artists"])

                    try:
                        if result["album"]["name"] != result["name"]:
                            t.info["extra"]["album"] = {
                                "name": result["album"]["name"],
                                "url": result["album"]["external_urls"]["spotify"]
                            }
                    except (AttributeError, KeyError):
                        pass

                    tracks.append(t)

                return tracks

            return

        if self.disabled:

            if [n for n in bot.music.nodes.values() if "spotify" in n.info.get("sourceManagers", [])]:
                return

            raise GenericError("**Spotifyリンクのサポートは一時的に無効になっています。**")

        url_type, url_id = matches.groups()

        if url_type == "track":

            result = await self.get_track_info(url_id)

            trackinfo = {
                'title': result["name"],
                'author': result["artists"][0]["name"] or "Unknown Artist",
                'length': result["duration_ms"],
                'identifier': result["id"],
                'isStream': False,
                'uri': result["external_urls"]["spotify"],
                'sourceName': 'spotify',
                'position': 0,
                'artworkUrl': result["album"]["images"][0]["url"],
            }

            try:
                trackinfo["isrc"] = result["external_ids"]["isrc"]
            except KeyError:
                pass

            t = LavalinkTrack(id_=encode_track(trackinfo)[1], info=trackinfo, requester=requester)

            t.info["extra"]["authors"] = [fix_characters(i['name']) for i in result['artists'] if f"feat. {i['name'].lower()}"
                                          not in result['name'].lower()]

            t.info["extra"]["authors_md"] = ", ".join(f"[`{a['name']}`]({a['external_urls']['spotify']})" for a in result["artists"])

            try:
                if result["album"]["name"] != result["name"] or result["album"]["total_tracks"] > 1:
                    t.info["extra"]["album"] = {
                        "name": result["album"]["name"],
                        "url": result["album"]["external_urls"]["spotify"]
                    }
            except (AttributeError, KeyError):
                pass

            return [t]

        data = {
            'loadType': 'PLAYLIST_LOADED',
            'playlistInfo': {'name': ''},
            'sourceName': "spotify",
            'tracks_data': [],
            'is_album': False,
            "thumb": ""
        }

        if url_type == "album":

            cache_key = f"partial:spotify:{url_type}:{url_id}"

            if not (result := bot.pool.playlist_cache.get(cache_key)):
                result = await self.get_album_info(url_id)
                bot.pool.playlist_cache[cache_key] = result

            try:
                thumb = result["tracks"][0]["album"]["images"][0]["url"]
            except:
                thumb = ""

            if result["tracks"] is None:
                raise GenericError("**指定されたアルバムリンクに結果がありませんでした...**")

            if len(result["tracks"]) < 2:

                track = result["tracks"][0]

                trackinfo = {
                    'title': track["name"],
                    'author': track["artists"][0]["name"] or "Unknown Artist",
                    'length': track["duration_ms"],
                    'identifier': track["id"],
                    'isStream': False,
                    'uri': track["external_urls"]["spotify"],
                    'sourceName': 'spotify',
                    'position': 0,
                    'artworkUrl': track["album"]["images"][0]["url"],
                }

                try:
                    trackinfo["isrc"] = track["external_ids"]["isrc"]
                except KeyError:
                    pass

                t = LavalinkTrack(id_=encode_track(trackinfo)[1], info=trackinfo, requester=requester)

                t.info["extra"]["authors"] = [fix_characters(i['name']) for i in track['artists'] if
                                              f"feat. {i['name'].lower()}"
                                              not in track['name'].lower()]

                t.info["extra"]["authors_md"] = ", ".join(
                    f"[`{a['name']}`]({a['external_urls']['spotify']})" for a in track["artists"])

                try:
                    if result["name"] != track["name"] or result["total_tracks"] > 1:
                        t.info["extra"]["album"] = {
                            "name": result["name"],
                            "url": result["external_urls"]["spotify"]
                        }
                except (AttributeError, KeyError):
                    pass

                return [t]

            data["playlistInfo"]["name"] = result["name"]
            data["playlistInfo"]["is_album"] = True

            for t in result["tracks"]["items"]:
                t["album"] = result

            tracks_data = result["tracks"]["items"]

        elif url_type == "artist":

            cache_key = f"partial:spotify:{url_type}:{url_id}"

            if not (result := bot.pool.playlist_cache.get(cache_key)):
                result = await self.get_artist_top(url_id)
                bot.pool.playlist_cache[cache_key] = result

            try:
                data["playlistInfo"]["name"] = "As mais tocadas de: " + \
                                               [a["name"] for a in result["tracks"][0]["artists"] if a["id"] == url_id][0]
            except IndexError:
                data["playlistInfo"]["name"] = "As mais tocadas de: " + result["tracks"][0]["artists"][0]["name"]
            tracks_data = result["tracks"]

        elif url_type == "playlist":

            cache_key = f"partial:spotify:{url_type}:{url_id}"

            if not (result := bot.pool.playlist_cache.get(cache_key)):
                result = await self.get_playlist_info(url_id)
                bot.pool.playlist_cache[cache_key] = result

            data["playlistInfo"]["name"] = result["name"]
            data["playlistInfo"]["thumb"] = result["images"][0]["url"]

            if result["tracks"]["items"] is None:
                raise GenericError("**指定されたプレイリストリンクに結果がありませんでした...**")

            tracks_data = [t["track"] for t in result["tracks"]["items"]]

        else:
            raise GenericError(f"**認識できない/サポートされていないSpotifyリンクです:**\n{query}")

        if not tracks_data:
            raise GenericError("**指定されたSpotifyリンクに結果がありませんでした...**")

        data["playlistInfo"]["selectedTrack"] = -1
        data["playlistInfo"]["type"] = url_type

        playlist = LavalinkPlaylist(data, url=query)

        playlist_info = playlist if url_type != "album" else None

        for t in tracks_data:

            if not t:
                continue

            try:
                thumb = t["album"]["images"][0]["url"]
            except (IndexError, KeyError):
                thumb = ""

            trackinfo = {
                'title': t["name"],
                'author': t["artists"][0]["name"] or "Unknown Artist",
                'length': t["duration_ms"],
                'identifier': t["id"],
                'isStream': False,
                'uri': t["external_urls"].get("spotify", f"https://www.youtube.com/results?search_query={quote(t['name'])}"),
                'sourceName': 'spotify',
                'position': 0,
                'artworkUrl': thumb,
            }

            try:
                trackinfo["isrc"] = t["external_ids"]["isrc"]
            except KeyError:
                pass

            track = LavalinkTrack(id_=encode_track(trackinfo)[1], info=trackinfo, requester=requester, playlist=playlist_info)

            try:
                if t["album"]["name"] != t["name"] or t["album"]["total_tracks"] > 1:
                    track.info["extra"]["album"] = {
                        "name": t["album"]["name"],
                        "url": t["album"]["external_urls"]["spotify"]
                    }
            except (AttributeError, KeyError):
                pass

            if t["artists"][0]["name"]:
                track.info["extra"]["authors"] = [fix_characters(i['name']) for i in t['artists'] if f"feat. {i['name'].lower()}" not in t['name'].lower()]
                track.info["extra"]["authors_md"] = ", ".join(f"[`{fix_characters(a['name'])}`](<" + a['external_urls'].get('spotify', f'https://www.youtube.com/results?search_query={quote(t["name"])}') + ">)" for a in t['artists'])
            else:
                track.info["extra"]["authors"] = ["Unknown Artist"]
                track.info["extra"]["authors_md"] = "`Unknown Artist`"

            playlist.tracks.append(track)

        return playlist
