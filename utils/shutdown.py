# -*- coding: utf-8 -*-
"""SIGTERM / SIGINT を受けたときに全プレイヤーのセッションを保存してから終了する。

以前はシグナルの処理がなく即座に終了していたため、再生位置やキューの変更が
定期保存 (既定 45 秒 / MongoDB 使用時 300 秒) の間隔ぶん失われていた。
また Docker では python が PID 1 になり、ハンドラのない SIGTERM は無視されるため
`docker stop` は 10 秒待ってから SIGKILL で強制終了していた。

Bot の close() は行わない。disnake の Client.close() は全ボイス接続を切断するため、
プレイヤー側が「VCから切断された」と判断して destroy() → セッション削除まで
進み、直前に保存したデータが消えるおそれがある。保存後はそのまま終了する
(VC から見た振る舞いは従来の強制終了と同じ)。
"""
from __future__ import annotations

import asyncio
import signal
import traceback
from typing import Any, Callable, Iterable, Optional

SHUTDOWN_SIGNALS = (signal.SIGTERM, signal.SIGINT)

# docker stop の既定の猶予 (10 秒) より短くする。
SAVE_TIMEOUT = 8.0


class GracefulShutdown:

    def __init__(
            self,
            loop: asyncio.AbstractEventLoop,
            get_bots: Callable[[], Iterable[Any]],
            exit_func: Callable[[int], None],
            timeout: float = SAVE_TIMEOUT,
    ):
        self.loop = loop
        self.get_bots = get_bots
        # 既定では utils.others.terminate_process (os._exit) を渡す。
        # tornado の IOLoop / run_until_complete のどちらで動いていても、
        # 残ったタスクやスレッドで終了が止まらないようにするため。
        self.exit_func = exit_func
        self.timeout = timeout
        self.task: Optional[asyncio.Task] = None

    def install(self) -> bool:
        """シグナルハンドラを登録する。登録できない環境 (Windows 等) では False を返し、従来どおりの動作になる。"""
        for sig in SHUTDOWN_SIGNALS:
            try:
                self.loop.add_signal_handler(sig, self.handle_signal, sig)
            except (NotImplementedError, RuntimeError, ValueError):
                # NotImplementedError: Windows の ProactorEventLoop
                # RuntimeError / ValueError: メインスレッド以外から呼んだ場合
                for registered in SHUTDOWN_SIGNALS:
                    try:
                        self.loop.remove_signal_handler(registered)
                    except (NotImplementedError, RuntimeError, ValueError):
                        pass
                return False
        return True

    def handle_signal(self, sig: signal.Signals) -> None:

        if self.task is not None:
            print(f"🛑 - {signal.Signals(sig).name} を再度受信したため、保存を待たずに強制終了します。", flush=True)
            self.exit_func(1)
            return

        print(f"🛑 - {signal.Signals(sig).name} を受信しました。プレイヤーのセッションを保存してから終了します...", flush=True)
        self.task = self.loop.create_task(self.run())

    async def run(self) -> None:
        try:
            saved, failed = await asyncio.wait_for(self.save_all_sessions(), timeout=self.timeout)
            print(f"💾 - プレイヤーのセッションを保存しました (成功: {saved}件 / 失敗: {failed}件)。", flush=True)
        except asyncio.TimeoutError:
            print(f"⚠️ - セッションの保存が {self.timeout:g} 秒以内に終わらなかったため、中断して終了します。", flush=True)
        except Exception:
            traceback.print_exc()
        finally:
            self.exit_func(0)

    async def save_all_sessions(self) -> tuple[int, int]:

        coros = []

        for bot in self.get_bots():

            cog = bot.get_cog("PlayerSession")
            music = getattr(bot, "music", None)

            if not cog or not music:
                continue

            for player in list(music.players.values()):
                coros.append(cog.save_info(player))

        results = await asyncio.gather(*coros, return_exceptions=True)

        failed = 0
        for result in results:
            if isinstance(result, BaseException):
                failed += 1
                traceback.print_exception(type(result), result, result.__traceback__)

        return len(results) - failed, failed
