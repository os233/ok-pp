"""ok-pp 任务基类：统一封装三模式后台输入路由、暂停感知轮询与游戏键位读取。"""

from __future__ import annotations

import time
from typing import Any, Callable, Iterator, Literal

from ok import BaseTask

from src.config import game_key_option

RuntimeMode = Literal["child_session_host", "child_session_internal", "desktop_background"]


class BasePPTask(BaseTask):
    """ok-pp 所有任务的统一基类。

    屏蔽三种运行模式之间的底层输入差异：
    - ``child_session_host``：宿主经 ``ChildSessionInteraction`` 驱动子会话内游戏；
    - ``child_session_internal``：应用本身运行在 ChildSession 内（如经 ok-manager 调度）；
    - ``desktop_background``：普通 Windows 桌面，优先走 ``PPInteraction`` 无感后台交互。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._active_time_paused_total: float = 0.0
        self._seen_executor_pause_start: float | None = None
        self._task_pause_started_at: float | None = None

    # ==================== 运行模式感知 ====================

    def _interaction(self) -> Any:
        return getattr(getattr(self, "executor", None), "interaction", None)

    def _device_manager(self) -> Any:
        return getattr(getattr(self, "executor", None), "device_manager", None)

    def _hwnd_adapter(self) -> Any:
        executor = getattr(self, "executor", None)
        if executor is not None:
            interaction = getattr(executor, "interaction", None)
            if interaction is not None and getattr(interaction, "hwnd_window", None) is not None:
                return interaction.hwnd_window
            dm = getattr(executor, "device_manager", None)
            if dm is not None and getattr(dm, "hwnd_window", None) is not None:
                return dm.hwnd_window
        return getattr(self, "hwnd", None)

    @property
    def runtime_mode(self) -> RuntimeMode:
        """返回当前任务所处的后台运行模式。"""
        hwnd_adapter = self._hwnd_adapter()
        interaction = self._interaction()
        if getattr(hwnd_adapter, "is_child_session", False) or (
            interaction is not None and type(interaction).__name__ == "ChildSessionInteraction"
        ):
            return "child_session_host"
        if getattr(self._device_manager(), "in_child_session", False):
            return "child_session_internal"
        return "desktop_background"

    @property
    def is_child_session_mode(self) -> bool:
        """当前是否运行在 ChildSession 隔离环境（宿主控子会话或处于子会话内部）。"""
        return self.runtime_mode in ("child_session_host", "child_session_internal")

    # ==================== 暂停感知时钟与循环 ====================

    def pause(self):
        if getattr(self, "_task_pause_started_at", None) is None:
            self._task_pause_started_at = time.monotonic()
        return super().pause()

    def unpause(self):
        started = getattr(self, "_task_pause_started_at", None)
        if started is not None:
            self._active_time_paused_total = getattr(self, "_active_time_paused_total", 0.0) + max(
                0.0, time.monotonic() - started
            )
            self._task_pause_started_at = None
        return super().unpause()

    def active_time(self) -> float:
        """返回排除框架与任务暂停时长后的单调活跃时钟（秒）。"""
        now = time.monotonic()
        paused_total = getattr(self, "_active_time_paused_total", 0.0)
        seen_pause_start = getattr(self, "_seen_executor_pause_start", None)
        executor = getattr(self, "executor", None)

        current_executor_pause = 0.0
        executor_pause_start = getattr(executor, "pause_start", None)
        # Headless MCP 独占执行期间常规调度器保持 paused=True，但当前任务本身处于活跃运行态
        in_exclusive_run = getattr(executor, "exclusive_owner", None) is not None
        if executor is not None and executor_pause_start is not None and not in_exclusive_run:
            if seen_pause_start is None:
                # 首次读取时同步基线，避免把任务启动前的历史暂停计入本次任务
                if getattr(executor, "paused", False):
                    current_executor_pause = max(0.0, time.time() - float(executor_pause_start))
                else:
                    self._seen_executor_pause_start = float(executor_pause_start)
            elif float(executor_pause_start) != seen_pause_start:
                duration = max(0.0, time.time() - float(executor_pause_start))
                if getattr(executor, "paused", False):
                    current_executor_pause = duration
                else:
                    paused_total += duration
                    self._active_time_paused_total = paused_total
                    self._seen_executor_pause_start = float(executor_pause_start)

        task_pause_started = getattr(self, "_task_pause_started_at", None)
        current_task_pause = max(0.0, now - task_pause_started) if task_pause_started is not None else 0.0
        return now - paused_total - current_executor_pause - current_task_pause

    def loop(
        self,
        time_out: float = 10.0,
        *,
        yield_frame: bool = True,
        raise_if_time_out: bool | type[BaseException] | BaseException = True,
        interval: float = 0.0,
    ) -> Iterator[Any]:
        """暂停感知的超时轮询生成器，替代裸写 ``while time.monotonic()``。

        基于 ``self.active_time()`` 计时（任务或执行器暂停期间计时自动冻结），默认每轮产出下一帧。
        """
        start = self.active_time()
        limit = max(0.0, float(time_out))
        executor = getattr(self, "executor", None)
        check_enabled = getattr(executor, "check_enabled", None)
        while self.active_time() - start < limit:
            if callable(check_enabled):
                check_enabled()
            yield self.next_frame() if yield_frame else None
            if not yield_frame and interval > 0:
                self.sleep(interval)

        if raise_if_time_out is True:
            raise TimeoutError(f"Loop time out after {limit:.2f}s.")
        if isinstance(raise_if_time_out, BaseException):
            raise raise_if_time_out
        if isinstance(raise_if_time_out, type) and issubclass(raise_if_time_out, BaseException):
            raise raise_if_time_out(f"Loop time out after {limit:.2f}s.")

    # ==================== 游戏键位与统一输入 ====================

    def game_key(self, name: str) -> str:
        """按中文动作名取游戏按键，例如 ``self.game_key("交互")``。"""
        keys = self.get_global_config(game_key_option)
        return keys.get(name) or game_key_option.default_config[name]

    def press(
        self,
        name: str,
        *,
        down_time: float = 0.05,
        after_sleep: float = 0.2,
        restore_focus: bool = True,
        foreground: bool | None = None,
    ) -> None:
        """按一次游戏内按键，在三种后台模式下自动路由最优通道。

        - ChildSession 模式（宿主控/子会话内）：直接发往子会话独立队列，不触发宿主切焦恢复；
        - 非 ChildSession 桌面模式：支持 ``PPInteraction`` 的空闲礼让焦脉冲自动归还焦点与后台消息双通道。
        """
        key = self.game_key(name)
        interaction = self._interaction()
        if not self.is_child_session_mode and hasattr(interaction, "foreground_keyboard"):
            interaction.send_key(
                key,
                down_time=down_time,
                foreground=foreground,
                restore_focus=restore_focus,
            )
            if after_sleep > 0:
                self.sleep(after_sleep)
            return
        self.send_key(key, down_time=down_time, after_sleep=after_sleep)

    def operate(self, fun: Callable[[], Any], *, block: bool = True, restore_cursor: bool = True) -> Any:
        """在批量鼠标保护上下文中执行多步 UI 点击；在 ChildSession / Pynput 模式下自动直通执行。"""
        interaction = self._interaction()
        if hasattr(interaction, "operate"):
            return interaction.operate(fun, block=block, restore_cursor=restore_cursor)
        return fun()

    def move_mouse_relative(self, dx: int, dy: int, *, steps: int = 5, delay: float = 0.005) -> bool:
        """发送相对鼠标位移以转动 3D 视角，自动兼容 PPInteraction、ChildSessionInteraction 与 Pynput。"""
        interaction = self._interaction()
        if interaction is None:
            return False

        if hasattr(interaction, "move_mouse_relative"):
            return bool(interaction.move_mouse_relative(dx, dy, steps=steps, delay=delay))

        # ChildSessionInteraction 暴露 move_relative(dx, dy)，按步长平滑拆分转发至子会话
        if hasattr(interaction, "move_relative"):
            total_steps = max(1, int(steps))
            base_dx, rem_dx = divmod(abs(int(dx)), total_steps)
            base_dy, rem_dy = divmod(abs(int(dy)), total_steps)
            sign_x = 1 if dx >= 0 else -1
            sign_y = 1 if dy >= 0 else -1
            for i in range(total_steps):
                step_dx = sign_x * (base_dx + (1 if i < rem_dx else 0))
                step_dy = sign_y * (base_dy + (1 if i < rem_dy else 0))
                if step_dx == 0 and step_dy == 0:
                    continue
                interaction.move_relative(step_dx, step_dy)
                if delay > 0 and i + 1 < total_steps:
                    self.sleep(delay)
            return True

        # ChildSession 内部运行的 PynputInteraction 回退：确保本会话内游戏置前再移动相对位移
        mouse_ctl = getattr(interaction, "mouse", None)
        if mouse_ctl is not None and hasattr(mouse_ctl, "move"):
            if hasattr(interaction, "clickable") and not interaction.clickable():
                return False
            mouse_ctl.move(int(dx), int(dy))
            return True

        return False

    def ensure_foreground(self) -> bool:
        """确保目标游戏窗口就绪可接收输入（ChildSession 宿主模式下仅置前子会话内窗口）。"""
        if self.runtime_mode == "child_session_host":
            hwnd_adapter = self._hwnd_adapter()
            if hwnd_adapter is not None and hasattr(hwnd_adapter, "bring_to_front"):
                return bool(hwnd_adapter.bring_to_front())
            return False

        interaction = self._interaction()
        if hasattr(interaction, "ensure_foreground"):
            return bool(interaction.ensure_foreground())

        hwnd_adapter = self._hwnd_adapter()
        if hwnd_adapter is not None and hasattr(hwnd_adapter, "bring_to_front"):
            return bool(hwnd_adapter.bring_to_front())
        return False
