"""暂停感知运行时钟桥接。

当处于任务上下文中时，自动绑定到当前 ``BasePPTask.active_time()`` 与 ``BasePPTask.sleep()``，
确保框架或任务暂停期间所有轮询、冷却与超时自动冻结；在离线单元测试或无任务上下文下
优雅回退到标准单调时钟。
"""

from __future__ import annotations

import time as _wall_time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_ACTIVE_TASK: ContextVar[Any] = ContextVar("ok_pp_active_task", default=None)


@contextmanager
def bind_task_clock(task: Any):
    """在当前协程/线程上下文内将 ``task_time`` 绑定到指定 ``BasePPTask`` 实例。"""
    token = _ACTIVE_TASK.set(task)
    try:
        yield
    finally:
        _ACTIVE_TASK.reset(token)


class _TaskClockProxy:
    """提供与 ``time.monotonic`` / ``time.sleep`` 一致的暂停感知接口。"""

    def monotonic(self) -> float:
        task = _ACTIVE_TASK.get()
        if task is not None and callable(getattr(task, "active_time", None)):
            return float(task.active_time())
        return float(_wall_time.monotonic())

    def sleep(self, seconds: float) -> None:
        sec = float(seconds)
        if sec <= 0:
            return
        task = _ACTIVE_TASK.get()
        if task is not None and callable(getattr(task, "sleep", None)):
            task.sleep(sec)
            return
        _wall_time.sleep(sec)


task_time = _TaskClockProxy()
