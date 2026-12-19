# -*- coding: utf-8 -*-
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import secrets
from os import environ
from traceback import print_exc
from typing import TYPE_CHECKING, Optional

import aiohttp
import disnake
import tornado.ioloop
import tornado.web
import tornado.websocket
from packaging import version
from tornado.escape import xhtml_escape

from config_loader import load_config
from utils.background_tasks import create_background_task

if TYPE_CHECKING:
    from utils.client import BotPool

logging.getLogger('tornado.access').disabled = True

users_ws = {}
bots_ws = []

minimal_version = version.parse("2.6.1")

# ボット接続 (全ユーザーのRPCデータを受信できる特権接続) を識別する共有シークレット。
# 以前はクライアントが送る "bot": true を無検証で信用しており、誰でもボットを
# 名乗って全ユーザーの再生情報を受信できた。
# RPC_BOT_SECRET が未設定の場合は起動ごとにランダムな値を生成する。同一プロセス内の
# 内蔵RPCサーバーと WSClient はこの値を共有するため、通常構成では設定不要。
# 別ホストのボットを同じRPCサーバーに接続する場合のみ、両方に同じ値を設定する。
_runtime_bot_secret = secrets.token_urlsafe(32)


def get_rpc_bot_secret(config: Optional[dict]) -> str:
    try:
        return str(config.get("RPC_BOT_SECRET") or "") or _runtime_bot_secret
    except AttributeError:
        return _runtime_bot_secret


def _secure_equals(a: str, b: str) -> bool:
    # compare_digest は非ASCIIの str を受け付けないため bytes で比較する。
    return secrets.compare_digest(str(a).encode("utf-8"), str(b).encode("utf-8"))


def is_local_request(request) -> bool:
    try:
        return ipaddress.ip_address(request.remote_ip).is_loopback
    except ValueError:
        return False

class IndexHandler(tornado.web.RequestHandler):

    def initialize(self, pool: Optional[BotPool] = None, message: str = "", config: dict = None):
        self.message = message
        self.pool = pool
        self.config = config

    async def prepare(self):

        bots = [asyncio.create_task(bot.wait_until_ready()) for bot in self.pool.bots if not bot.is_ready()]

        if bots:
            self.write("")
            await self.flush()
            await asyncio.wait(bots, timeout=7)

    async def get(self):

        try:
            killing_state = self.pool.killing_state
        except Exception:
            killing_state = False

        if killing_state is True:
            self.write('<h1 style=\"font-size:5vw\">アプリケーションはまもなく再起動されます...</h1>')
            return

        msg = ""

        if self.message:
            msg += self.message.replace("\n", "</br>")

        style = """<style>
        table, th, td {
            border:1px solid black;
            text-align: center;
        }
        a {
          color: blue;
          visited: blue;
        }
        </style>"""

        failed_bots = []
        pending_bots = []
        ready_bots = []

        kwargs = {}

        # 例外文字列は内部情報を含み得るため、ローカルからのアクセス時のみ表示する。
        # また値は生のHTMLとして出力されるためエスケープする。
        show_details = is_local_request(self.request)

        for identifier, exception in self.pool.failed_bots.items():
            if show_details:
                failed_bots.append(f"<tr><td>{xhtml_escape(str(identifier))}</td><td>{xhtml_escape(str(exception))}</td></tr>")
            else:
                failed_bots.append(f"<tr><td>{xhtml_escape(str(identifier))}</td></tr>")

        for bot in sorted(self.pool.bots, key=lambda b: len(b.guilds)):

            if bot.is_ready():
                avatar = bot.user.display_avatar.replace(size=256, static_format="png").url
                guilds = len(bot.guilds)
                ready_bots.append(
                    f"<tr><td><img src=\"{avatar}\" width=128 height=128 alt=\"avatar\"></td>\n"
                    "<td style=\"padding-top: 10px ; padding-bottom: 10px; padding-left: 10px; padding-right: 10px\">"
                    f"追加:<br><a href=\"{disnake.utils.oauth_url(bot.user.id, permissions=disnake.Permissions(bot.config['INVITE_PERMISSIONS']), scopes=('bot', 'applications.commands'), **kwargs)}\" "
                    f"rel=\"nofollow\" target=\"_blank\">{xhtml_escape(str(bot.user))}</a>" + (f"<br>サーバー数: {guilds}" if guilds else "") + "</td></tr>"
                )
            else:
                pending_bots.append(f"<tr><td>{xhtml_escape(str(bot.identifier))}</td></tr>")

        if ready_bots:
            msg += f"\n<p style=\"font-size:20px\">利用可能なボット:</p>" \
                   f"{style}\n<table cellpadding=\"3\">{''.join(ready_bots)}</table>"

        if pending_bots:
            msg += f"\n<p style=\"font-size:20px\">起動中のボット:</p>" \
                   f"{style}\n<table cellpadding=\"10\">{''.join(pending_bots)}</table>\n" \
                   f"注意: ボットが利用可能かどうか確認するには、ページを再読み込みしてください。"

        if failed_bots:

            failed_table_style = """<style>
            table, th, td {
                border:1px solid black;
                text-align: left;
            }
            </style>"""

            msg += f"\n<p style=\"font-size:20px\">ENV/SECRET/.envに設定された以下のトークンは" \
                   f"初期化に失敗しました:</p>" \
                   f"{failed_table_style}\n<table cellpadding=\"10\">{''.join(failed_bots)}</table>"

        ws_url = "<Body onLoad=\" rpcUrl()\" ><p id=\"url\" style=\"color:blue\"></p><script>function rpcUrl(){document." \
                     "getElementById(\"url\").innerHTML = window.location.href.replace(\".replit.dev\", \".replit.dev:443\").replace(\"http\", \"ws\")" \
                     ".replace(\"https\", \"wss\") + \"ws\"}</script></body>"

        msg += f"<p><a href=\"https://github.com/zRitsu/DC-MusicBot-RPC" \
              f"/releases\" target=\"_blank\">リッチプレゼンスアプリはこちらからダウンロードしてください。</a></p>RPCアプリに追加するリンク" \
              f": {ws_url}"

        if self.config["ENABLE_RPC_AUTH"]:
            msg += "\nアプリに設定するトークンを取得することを忘れないでください。/rich_presence コマンドを使用してトークンを取得できます。\n<br><br>"

        msg += f"\nデフォルトプレフィックス: {xhtml_escape(str(self.pool.config['DEFAULT_PREFIX']))}<br><br>"

        if self.pool.commit:
            msg += f"\n現在のコミット: <a href=\"{self.pool.remote_git_url}/commit/{self.pool.commit}\" target=\"_blank\">{self.pool.commit[:7]}</a>"

        self.write(msg)


class WebSocketHandler(tornado.websocket.WebSocketHandler):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_ids: list = []
        self.bot_ids: list = []
        self.token = ""
        self.blocked = False
        self.auth_enabled = False

    def initialize(self, config: Optional[dict] = None):
        self.config = config or {}

    def reject(self, reason: str):
        try:
            self.write_message(json.dumps({"op": "disconnect", "reason": reason}))
        except tornado.websocket.WebSocketClosedError:
            pass
        self.close(code=4200)

    def on_message(self, message):

        # 以前は不正なフレームで例外がそのまま抜けていた。
        try:
            data = json.loads(message)
        except (TypeError, ValueError):
            self.reject("不正なデータです。")
            return

        if not isinstance(data, dict):
            self.reject("不正なデータです。")
            return

        ws_id = data.get("user_ids")
        bot_id = data.get("bot_id")
        token = data.pop("token", "") or ""
        bot_secret = data.pop("bot_secret", "") or ""

        if not isinstance(token, str) or not isinstance(bot_secret, str):
            self.reject("不正なデータです。")
            return

        try:
            app_version = version.parse(str(data.get("version", "0")))
        except version.InvalidVersion:
            app_version = version.parse("0")

        if bot_id and not ws_id and not self.bot_ids:
            # ボット→ユーザー方向の配信は、認証済みのボット接続からのみ受け付ける
            # (以前は任意の接続から任意のユーザーへデータを送り込めた)。
            return

        self.auth_enabled = data.pop("auth_enabled", False)

        if not ws_id:

            if not bot_id:
                print(f"切断中: ユーザーIDがありません {self.request.remote_ip}\nデータ: {data}")
                self.write_message(json.dumps({"op": "disconnect", "reason": "ユーザーIDがないため切断しています"}))
                self.close(code=4200)
                return

            try:

                if self.auth_enabled:

                    # 定時間比較でトークンを推測する手がかりを与えない。
                    if not _secure_equals(users_ws[data["user"]].token, token):

                        if users_ws[data["user"]].blocked:
                            return

                        data.update(
                            {
                                "op": "exception",
                                "message": "無効なトークンです！念のため、ボットのコマンド /rich_presence を使用して"
                                           "新しいトークンを生成してください。"
                            }
                        )

                        for d in ("token", "track", "info"):
                            data.pop(d, None)

                        users_ws[data["user"]].blocked = True

                    else:
                        users_ws[data["user"]].blocked = False

                users_ws[data["user"]].write_message(json.dumps(data))

            except KeyError:
                pass
            except Exception as e:
                print(f"ユーザー [{data['user']}] のRPCデータ処理中にエラーが発生しました: {repr(e)}")

            return

        if not isinstance(ws_id, list) or not all(isinstance(i, int) for i in ws_id):
            self.reject("ユーザーIDの形式が不正です。")
            return

        is_bot = data.pop("bot", False)

        if is_bot:

            if not _secure_equals(bot_secret, get_rpc_bot_secret(self.config)):
                print(f"🚫 - ボット接続を拒否しました (シークレット不一致): {ws_id} {self.request.remote_ip}")
                self.reject("ボット接続の認証に失敗しました。RPC_BOT_SECRET を確認してください。")
                return

            print(f"🤖 - 新しい接続 - Bot: {ws_id} {self.request.remote_ip}")
            self.bot_ids = ws_id
            if self not in bots_ws:
                bots_ws.append(self)
            return

        if app_version < minimal_version:
            self.write_message(json.dumps({"op": "disconnect", "reason": "アプリのバージョンがサポートされていません！最新バージョンのアプリ"
                                         f"（{minimal_version} 以上）を使用していることを確認してください。"}))
            self.close(code=4200)
            return

        if len(ws_id) > 3:
            self.write_message(json.dumps({"op": "disconnect", "reason": "3人以上のユーザーを同時に接続しようとしています..."}))
            self.close(code=4200)
            return

        if len(token) not in (0, 50):
            self.write_message(
                json.dumps({"op": "disconnect", "reason": "トークンは50文字である必要があります..."}))
            self.close(code=4200)
            return

        # トークン認証を使っている既存セッションは、同じトークンを持つ接続でしか
        # 置き換えられないようにする。以前は任意のユーザーIDを名乗るだけで
        # 正規ユーザーの接続を切断して乗っ取れた。
        for u_id in ws_id:
            current = users_ws.get(u_id)
            if current is not None and current is not self and current.token and \
                    not _secure_equals(current.token, token):
                self.reject("このユーザーは別のトークンで既に接続されています。")
                return

        self.user_ids = ws_id

        print("\n".join(f"👤 - 新しい接続 - ユーザー: {u}" for u in self.user_ids))

        for u_id in ws_id:
            try:
                current = users_ws[u_id]
            except KeyError:
                pass
            else:
                if current is not self:
                    try:
                        current.write_message(json.dumps({"op": "disconnect",
                                                          "reason": "別の場所で新しいセッションが開始されました..."}))
                        current.close(code=4200)
                    except Exception:
                        pass
            users_ws[u_id] = self

        self.token = token

        for w in bots_ws:

            try:
                w.write_message(json.dumps(data))
            except Exception as e:
                print(f"🤖 - ボット {w.bot_ids} のRPCデータ処理中にエラーが発生しました: {repr(e)}")

    def check_origin(self, origin: str):
        # RPCアプリはブラウザではないため、既定では従来どおり全て許可する。
        # RPC_ALLOWED_ORIGINS (空白区切り) を設定すると、ブラウザ由来の接続
        # (Cross-Site WebSocket Hijacking) をその一覧に制限できる。
        allowed = str(self.config.get("RPC_ALLOWED_ORIGINS") or "").split()
        if not allowed:
            return True
        return origin in allowed

    def on_close(self):

        if self.user_ids:
            print("\n".join(f"👤 - 接続終了 - ユーザー: {u}" for u in self.user_ids))
            for u_id in self.user_ids:
                # 後から同じIDで接続した別セッションを消さないようにする。
                if users_ws.get(u_id) is self:
                    del users_ws[u_id]
            return

        if not self.bot_ids:
            print(f"接続終了 - IP: {self.request.remote_ip}")

        else:

            print(f"🌐 - 接続終了 - Bot ID: {self.bot_ids}")

            data = {"op": "close", "bot_id": self.bot_ids}

            for w in users_ws.values():

                if w.blocked:
                    continue

                try:
                    w.write_message(json.dumps(data))
                except Exception as e:
                    print(
                        f"👤 - ユーザー [{', '.join(str(i) for i in w.user_ids)}] のRPCデータ処理中にエラーが発生しました: {repr(e)}")

        # append される前に切断された場合や二重に on_close が走った場合、
        # list.remove は ValueError を投げて切断処理を中断してしまう。
        if self in bots_ws:
            bots_ws.remove(self)


class WSClient:

    def __init__(self, url: str, pool: BotPool):
        self.url: str = url
        self.pool = pool
        self.all_bots = None
        self.connection = None
        self.backoff: int = 7
        self.data: dict = {}
        self.session: Optional[aiohttp.ClientSession] = None
        self.connect_task = []

    async def connect(self):

        for t in self.connect_task:
            try:
                t.cancel()
            except Exception:
                continue

        if not self.session:
            self.session = aiohttp.ClientSession()

        self.connection = await self.session.ws_connect(self.url, heartbeat=30)

        self.backoff = 7

        print("🌐 - RPCクライアントが接続されました。ボットのRPCを同期中...")

        if not self.all_bots:
            self.all_bots = self.pool.get_all_bots()

        self.connect_task = [asyncio.create_task(self.connect_bot_rpc())]

    @property
    def is_connected(self):
        return self.connection and not self.connection.closed

    async def connect_bot_rpc(self):

        bot_ids = set()

        for bot in self.all_bots:
            await bot.wait_until_ready()
            bot_ids.add(bot.user.id)

        if not bot_ids:
            print("🌐 - RPCサーバーへの接続をスキップしました: ボットリストが空です...")
            return

        await self.send({"user_ids": list(bot_ids), "bot": True, "auth_enabled": self.pool.config["ENABLE_RPC_AUTH"],
                         "bot_secret": get_rpc_bot_secret(self.pool.config)})

        await asyncio.sleep(1)

        for bot in self.all_bots:
            for player in bot.music.players.values():

                if not player.guild.me.voice:
                    continue

                if player.guild.me.voice.channel.voice_states:
                    create_background_task(bot.loop, player.process_rpc(player.last_channel))

        print("🌐 - [RPCクライアント] - RPCデータが正常に同期されました。")

    async def send(self, data: dict):

        if not self.is_connected:
            return

        try:
            await self.connection.send_json(data)
        except Exception:
            print_exc()

    def clear_tasks(self):

        for t in self.connect_task:
            try:
                t.cancel()
            except Exception:
                continue

        self.connect_task.clear()

    async def ws_loop(self):

        while True:

            try:

                if not self.is_connected:
                    self.clear_tasks()
                    await self.connect()

            except Exception as e:
                if isinstance(e, aiohttp.WSServerHandshakeError):
                    print(f"🌐 - RPCサーバーへの接続に失敗しました。{int(self.backoff)}秒後に再試行します。")
                else:
                    print(f"🌐 - RPCサーバーとの接続が切断されました - {int(self.backoff)}秒後に再接続します。")

                await asyncio.sleep(self.backoff)
                self.backoff *= 2.5
                continue

            message = await self.connection.receive()

            if message.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                print(f"🌐 - RPC Websocketが閉じられました: {message.extra}\n{self.backoff}秒後に再接続します")
                await asyncio.sleep(self.backoff)
                continue

            elif message.type in (aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.CLOSE):
                print(f"🌐 - RPC Websocketが終了しました: {message.extra}")
                return

            try:
                data = json.loads(message.data)
            except (TypeError, ValueError):
                continue

            if not isinstance(data, dict):
                continue

            users: list = data.get("user_ids")

            if not users:
                continue

            op = data.get("op")

            if op == "rpc_update":

                for bot in self.all_bots:
                    for player in bot.music.players.values():
                        if not player.guild.me.voice:
                            continue
                        vc = player.guild.me.voice.channel
                        vc_user_ids = [i for i in vc.voice_states if i in users]
                        if vc_user_ids:
                            create_background_task(bot.loop, player.process_rpc(vc))
                            for i in vc_user_ids:
                                users.remove(i)


def run_app(pool: BotPool, message: str = "", config: dict = None):

    if not config:
        try:
            config = pool.config
        except IndexError:
            pass

    app = tornado.web.Application([
        (r'/', IndexHandler, {'pool': pool, 'message': message, 'config': config}),
        (r'/ws', WebSocketHandler, {'config': config}),
    ])

    app.listen(port=config.get("PORT") or environ.get("PORT", 80))


def start(pool: BotPool, message="", config: dict = None):
    if not config:
        config = load_config()
    run_app(pool, message, config)
    tornado.ioloop.IOLoop.instance().start()


if __name__ == '__main__':
    start(BotPool())
