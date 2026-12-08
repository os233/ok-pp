"""BasePPTask 三模式后台路由与暂停感知 loop() 单元测试。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.tasks.BasePPTask import BasePPTask


class _FakeChildSessionInteraction:
    pass


# 模拟 ok-script 的 ChildSessionInteraction 类名以便验证运行模式识别
_FakeChildSessionInteraction.__name__ = "ChildSessionInteraction"


def _make_bare_task(*, interaction=None, hwnd_window=None, in_child_session: bool = False) -> BasePPTask:
    task = BasePPTask.__new__(BasePPTask)
    dm = SimpleNamespace(in_child_session=in_child_session, hwnd_window=hwnd_window)
    task._executor = SimpleNamespace(interaction=interaction, device_manager=dm)
    task._held_input_keys = set()
    task._held_input_buttons = set()
    task._active_time_paused_total = 0.0
    task.info_set = MagicMock()
    task.sleep = MagicMock()
    task.send_key = MagicMock()
    task.next_frame = MagicMock(return_value="frame")
    task.get_global_config = MagicMock(return_value={"手机": "esc", "交互": "f"})
    return task


def test_runtime_mode_detects_all_three_modes():
    cs_window = SimpleNamespace(is_child_session=True, bring_to_front=MagicMock(return_value=True))
    t_host = _make_bare_task(interaction=_FakeChildSessionInteraction(), hwnd_window=cs_window)
    assert t_host.runtime_mode == "child_session_host"
    assert t_host.is_child_session_mode is True

    t_internal = _make_bare_task(interaction=SimpleNamespace(), in_child_session=True)
    assert t_internal.runtime_mode == "child_session_internal"
    assert t_internal.is_child_session_mode is True

    t_desktop = _make_bare_task(interaction=SimpleNamespace(foreground_keyboard=True))
    assert t_desktop.runtime_mode == "desktop_background"
    assert t_desktop.is_child_session_mode is False


def test_press_routes_differently_for_child_session_and_desktop():
    # 桌面后台模式：走 PPInteraction 扩展参数（restore_focus / foreground）
    pp_inter = SimpleNamespace(foreground_keyboard=True, send_key=MagicMock(return_value=True))
    t_desktop = _make_bare_task(interaction=pp_inter)
    t_desktop.press("手机", down_time=0.06, after_sleep=0.1, restore_focus=True, foreground=False)
    pp_inter.send_key.assert_called_once_with("esc", down_time=0.06, foreground=False, restore_focus=True)
    t_desktop.sleep.assert_called_once_with(0.1)
    t_desktop.send_key.assert_not_called()

    # ChildSession 宿主模式：直接走 BaseTask.send_key，不触发宿主切焦恢复
    cs_window = SimpleNamespace(is_child_session=True)
    t_cs = _make_bare_task(interaction=_FakeChildSessionInteraction(), hwnd_window=cs_window)
    t_cs.press("交互", down_time=0.05, after_sleep=0.2)
    t_cs.send_key.assert_called_once_with("f", down_time=0.05, after_sleep=0.2)


def test_move_mouse_relative_supports_pp_child_session_and_pynput():
    # 1. PPInteraction: move_mouse_relative
    pp_inter = SimpleNamespace(move_mouse_relative=MagicMock(return_value=True))
    t_pp = _make_bare_task(interaction=pp_inter)
    assert t_pp.move_mouse_relative(50, -20, steps=4, delay=0.01) is True
    pp_inter.move_mouse_relative.assert_called_once_with(50, -20, steps=4, delay=0.01)

    # 2. ChildSessionInteraction: move_relative 分步拆分
    moves = []
    cs_inter = _FakeChildSessionInteraction()
    cs_inter.move_relative = lambda dx, dy: moves.append((dx, dy))
    t_cs = _make_bare_task(interaction=cs_inter, hwnd_window=SimpleNamespace(is_child_session=True))
    assert t_cs.move_mouse_relative(11, -5, steps=3, delay=0.005) is True
    assert sum(dx for dx, _ in moves) == 11
    assert sum(dy for _, dy in moves) == -5
    assert len(moves) == 3

    # 子会话内部的当前交互实现提供相对位移能力。
    pynput_inter = SimpleNamespace(move_relative=MagicMock(return_value=True))
    t_pynput = _make_bare_task(interaction=pynput_inter, in_child_session=True)
    assert t_pynput.move_mouse_relative(30, 15, steps=1) is True
    pynput_inter.move_relative.assert_called_once_with(30, 15)


def test_ensure_foreground_uses_hwnd_adapter_in_child_session():
    cs_window = SimpleNamespace(is_child_session=True, bring_to_front=MagicMock(return_value=True))
    t_cs = _make_bare_task(interaction=_FakeChildSessionInteraction(), hwnd_window=cs_window)
    assert t_cs.ensure_foreground() is True
    cs_window.bring_to_front.assert_called_once()


def test_loop_is_pause_aware_and_handles_timeout_policies():
    # 模拟 active_time：前三次在超时内，第四次到达超时边界
    ticks = iter([0.0, 0.2, 0.5, 1.0])
    task = _make_bare_task()
    task.active_time = MagicMock(side_effect=lambda: next(ticks))

    seen = []
    with pytest.raises(TimeoutError):
        for frame in task.loop(time_out=1.0):
            seen.append(frame)
    assert seen == ["frame", "frame"]

    # raise_if_time_out=False 正常退出且 yield_frame=False 不取帧
    ticks2 = iter([0.0, 0.4, 1.2])
    task2 = _make_bare_task()
    task2.active_time = MagicMock(side_effect=lambda: next(ticks2))
    out = list(task2.loop(time_out=1.0, yield_frame=False, raise_if_time_out=False))
    assert out == [None]
    task2.next_frame.assert_not_called()


def test_active_time_excludes_task_and_executor_pause():
    task = _make_bare_task()
    task._active_time_paused_total = 0.0
    task._seen_executor_pause_start = None
    task._task_pause_started_at = None
    task._executor.paused = False
    task._executor.pause_start = 100.0

    # 基线时刻 monotonic=10.0，随后任务暂停 5 秒期间活跃时间保持冻结
    from unittest.mock import patch

    with patch("src.tasks.BasePPTask.time.monotonic", return_value=10.0):
        t0 = task.active_time()
        task._task_pause_started_at = 10.0

    with patch("src.tasks.BasePPTask.time.monotonic", return_value=15.0):
        t_paused = task.active_time()

    assert t_paused == pytest.approx(t0)


def test_active_time_advances_in_mcp_exclusive_mode_even_when_executor_paused():
    """回归验证：Headless MCP 独占执行期间 executor.paused=True，但 active_time 必须正常推进。"""
    from unittest.mock import patch

    task = _make_bare_task()
    task._active_time_paused_total = 0.0
    task._seen_executor_pause_start = None
    task._task_pause_started_at = None
    task._executor.paused = True
    task._executor.pause_start = 100.0
    task._executor.exclusive_owner = "mcp:run-1"

    with (
        patch("src.tasks.BasePPTask.time.monotonic", side_effect=[10.0, 12.5]),
        patch("src.tasks.BasePPTask.time.time", side_effect=[101.0, 103.5]),
    ):
        t0 = task.active_time()
        t1 = task.active_time()

    assert t1 - t0 == pytest.approx(2.5)


def test_focus_wait_freezes_time_releases_then_restores_holds():
    from unittest.mock import patch

    clock = [10.0]
    focused = [False]
    interaction = SimpleNamespace(
        input_ready=lambda: focused[0], foreground_keyboard=True,
        release_all=MagicMock(), send_key_down=MagicMock(return_value=True), mouse_down=MagicMock(),
    )
    task = _make_bare_task(interaction=interaction, hwnd_window=SimpleNamespace(exists=True))
    task._held_input_keys = {"w"}
    task._held_input_buttons = {"left"}
    task._executor.check_enabled = MagicMock()

    def wait(_seconds):
        clock[0] += 8.0
        assert task.active_time() == 10.0
        assert task._held_input_keys == set()
        assert task._held_input_buttons == set()
        focused[0] = True

    task._executor.sleep = wait
    with patch("src.tasks.BasePPTask.time.monotonic", side_effect=lambda: clock[0]):
        task.wait_for_input_ready()
        assert task.active_time() == 10.0
        clock[0] += 2.0
        assert task.active_time() == 12.0
    interaction.release_all.assert_called_once()
    interaction.send_key_down.assert_called_once_with("w", foreground=None)
    interaction.mouse_down.assert_called_once_with(-1, -1, key="left", move=False)


def test_stop_during_focus_wait_does_not_restore_inputs():
    from ok import TaskDisabledException

    interaction = SimpleNamespace(input_ready=lambda: False, release_all=MagicMock())
    task = _make_bare_task(interaction=interaction)
    task._held_input_keys = {"w"}
    task._executor.check_enabled = MagicMock(side_effect=TaskDisabledException())
    with pytest.raises(TaskDisabledException):
        task.wait_for_input_ready()
    assert task._held_input_keys == set()
    assert task._input_wait_active_at is None


@pytest.mark.parametrize("internal", [False, True])
def test_child_input_never_checks_host_foreground(internal):
    interaction = SimpleNamespace(input_ready=MagicMock(side_effect=AssertionError("不能读取宿主焦点")))
    task = _make_bare_task(
        interaction=interaction, hwnd_window=SimpleNamespace(is_child_session=not internal),
        in_child_session=internal,
    )
    task.wait_for_input_ready()
    interaction.input_ready.assert_not_called()
