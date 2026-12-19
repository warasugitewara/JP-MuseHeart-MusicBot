import asyncio
import signal
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from typing import cast

from utils.shutdown import GracefulShutdown


class FakeCog:

    def __init__(self, delay: float = 0, fail_for: tuple = ()):
        self.saved = []
        self.delay = delay
        self.fail_for = fail_for

    async def save_info(self, player):
        if self.delay:
            await asyncio.sleep(self.delay)
        if player in self.fail_for:
            raise RuntimeError("save failed")
        self.saved.append(player)


class FakeMusic:

    def __init__(self, players: dict):
        self.players = players


class FakeBot:

    def __init__(self, cog, players: dict, with_music: bool = True):
        self._cog = cog
        if with_music:
            self.music = FakeMusic(players)

    def get_cog(self, name):
        return self._cog if name == "PlayerSession" else None


class FakeLoop:
    """add_signal_handler に対応していない環境 (Windows) を模したループ。"""

    def add_signal_handler(self, *args):
        raise NotImplementedError

    def remove_signal_handler(self, *args):
        raise NotImplementedError


def run_quietly(coro):
    with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        return asyncio.run(coro)


class GracefulShutdownTest(unittest.TestCase):

    def test_saves_every_player_of_every_bot_then_exits_with_zero(self):

        cog1, cog2 = FakeCog(), FakeCog()
        bots = [
            FakeBot(cog1, {1: "p1", 2: "p2"}),
            FakeBot(cog2, {3: "p3"}),
            FakeBot(None, {4: "p4"}),  # PlayerSession が読み込まれていない
            FakeBot(cog2, {}, with_music=False),  # music 未初期化
        ]
        exits = []

        async def main():
            shutdown = GracefulShutdown(asyncio.get_running_loop(), lambda: bots, exits.append)
            shutdown.handle_signal(signal.SIGTERM)
            assert shutdown.task is not None
            await shutdown.task

        run_quietly(main())

        self.assertEqual(sorted(cog1.saved), ["p1", "p2"])
        self.assertEqual(cog2.saved, ["p3"])
        self.assertEqual(exits, [0])

    def test_one_failure_does_not_stop_other_saves(self):

        cog = FakeCog(fail_for=("p1",))
        exits = []

        async def main():
            shutdown = GracefulShutdown(asyncio.get_running_loop(), lambda: [FakeBot(cog, {1: "p1", 2: "p2"})], exits.append)
            result = await shutdown.save_all_sessions()
            self.assertEqual(result, (1, 1))

        run_quietly(main())

        self.assertEqual(cog.saved, ["p2"])

    def test_exits_even_if_saving_exceeds_timeout(self):

        cog = FakeCog(delay=10)
        exits = []

        async def main():
            shutdown = GracefulShutdown(asyncio.get_running_loop(), lambda: [FakeBot(cog, {1: "p1"})], exits.append, timeout=0.05)
            shutdown.handle_signal(signal.SIGTERM)
            assert shutdown.task is not None
            await shutdown.task

        run_quietly(main())

        self.assertEqual(cog.saved, [])
        self.assertEqual(exits, [0])

    def test_second_signal_forces_exit_without_waiting(self):

        cog = FakeCog(delay=10)
        exits = []

        async def main():
            shutdown = GracefulShutdown(asyncio.get_running_loop(), lambda: [FakeBot(cog, {1: "p1"})], exits.append)
            shutdown.handle_signal(signal.SIGTERM)
            shutdown.handle_signal(signal.SIGINT)
            self.assertEqual(exits, [1])
            assert shutdown.task is not None
            shutdown.task.cancel()

        run_quietly(main())

    def test_install_returns_false_where_signal_handlers_are_unsupported(self):

        shutdown = GracefulShutdown(cast(asyncio.AbstractEventLoop, FakeLoop()), lambda: [], lambda code: None)
        self.assertFalse(shutdown.install())

    @unittest.skipUnless(hasattr(signal, "SIGKILL"), "POSIX のみ (Windows のループは add_signal_handler 非対応)")
    def test_install_registers_handlers_on_posix(self):

        async def main():
            loop = asyncio.get_running_loop()
            shutdown = GracefulShutdown(loop, lambda: [], lambda code: None)
            self.assertTrue(shutdown.install())
            for sig in (signal.SIGTERM, signal.SIGINT):
                self.assertTrue(loop.remove_signal_handler(sig))

        asyncio.run(main())

    @unittest.skipUnless(hasattr(signal, "SIGKILL"), "POSIX のみ (Windows のループは add_signal_handler 非対応)")
    def test_real_sigterm_saves_and_exits(self):

        import os

        cog = FakeCog()
        exits = []

        async def main():
            loop = asyncio.get_running_loop()
            shutdown = GracefulShutdown(loop, lambda: [FakeBot(cog, {1: "p1"})], exits.append)
            self.assertTrue(shutdown.install())
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                for _ in range(100):
                    if exits:
                        break
                    await asyncio.sleep(0.01)
            finally:
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.remove_signal_handler(sig)

        run_quietly(main())

        self.assertEqual(cog.saved, ["p1"])
        self.assertEqual(exits, [0])


if __name__ == "__main__":
    unittest.main()
