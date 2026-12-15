import asyncio
import gc
import unittest

from utils import background_tasks
from utils.background_tasks import create_background_task


class BackgroundTaskTest(unittest.TestCase):

    def test_task_is_kept_until_done_and_released_after(self):

        async def main():
            gate = asyncio.get_running_loop().create_future()
            done = []

            async def work():
                # gate はこのタスクからしか参照されないため、参照を持たないと GC で消え得る
                await gate
                done.append(True)

            task = create_background_task(asyncio.get_running_loop(), work())
            task_id = id(task)
            del task
            gc.collect()

            self.assertIn(task_id, {id(t) for t in background_tasks._background_tasks})

            gate.set_result(None)
            for _ in range(3):
                await asyncio.sleep(0)

            self.assertEqual(done, [True])
            self.assertNotIn(task_id, {id(t) for t in background_tasks._background_tasks})

        asyncio.run(main())

    def test_returns_the_task(self):

        async def main():
            async def work():
                return 42

            task = create_background_task(asyncio.get_running_loop(), work())
            self.assertIsInstance(task, asyncio.Task)
            self.assertEqual(await task, 42)

        asyncio.run(main())


if __name__ == "__main__":
    unittest.main()
