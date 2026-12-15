# -*- coding: utf-8 -*-
from __future__ import annotations

import asyncio
from typing import Coroutine, Any

# イベントループはタスクを弱参照でしか持たないため、create_task() の戻り値をどこにも
# 保持しないと、実行途中のタスクがガベージコレクションで消えることがある
# (Python 公式ドキュメントの asyncio.create_task の注意書きを参照)。
# 投げっぱなしのタスクはここで完了まで強参照を持っておく。
_background_tasks: set[asyncio.Task] = set()


def create_background_task(loop: asyncio.AbstractEventLoop, coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """loop.create_task(coro) と同じだが、完了するまでタスクへの参照を保持する。"""
    task = loop.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task
