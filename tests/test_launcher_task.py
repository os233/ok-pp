"""LauncherTask 启动器接管逻辑的离线单元测试（零真实 Win32 / 进程副作用）。"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from ok import TaskDisabledException

from src.config import GAME_EXE, GAME_HWND_CLASS
from src.tasks.LauncherTask import LauncherTask, classify_launcher_button


def _make_bare_launcher_task(*, in_child_session: bool = False, uses_child_session: bool = False, connected: bool = True):
    """构造无真实外部依赖的 LauncherTask 与桩执行器/设备管理器。"""
    task = object.__new__(LauncherTask)
    task._active_time_paused_total = 0.0
    task._seen_executor_pause_start = None
    task._task_pause_started_at = None
    task.enable_after_start = True
    task.info_set = MagicMock()
    task.log_info = MagicMock()
    task.sleep = MagicMock()
    task.get_global_config = MagicMock(
        return_value={
            "启动模式": "自动识别",
            "Google Play 协议": "googleplaygames://launch/?pid=2&id=com.HoYoverse.Planet",
            "等待启动超时(秒)": 180,
        }
    )

    preferred_device = {
        "imei": "pc_300",
        "device": "windows",
        "nick": "PetitPlanet",
        "connected": False,
        "width": 0,
        "height": 0,
        "resolution": "",
    }
    hwnd_window = SimpleNamespace(
        hwnd=300 if connected else 0,
        width=1920,
        height=1080,
        is_child_session=uses_child_session,
    )
    dm = SimpleNamespace(
        in_child_session=in_child_session,
        uses_child_session=MagicMock(return_value=uses_child_session),
        hwnd_window=hwnd_window,
        ensure_capture=MagicMock(),
        do_refresh=MagicMock(),
        get_preferred_device=MagicMock(return_value=preferred_device),
    )

    executor = SimpleNamespace(
        device_manager=dm,
        interaction=SimpleNamespace(hwnd_window=hwnd_window),
        paused=False,
        pause_start=None,
        exclusive_owner=None,
        exit_event=SimpleNamespace(wait=MagicMock(return_value=False)),
        check_enabled=MagicMock(),
        connected=MagicMock(return_value=connected),
    )
    task._executor = executor
    return task, dm, executor, preferred_device


def test_classify_launcher_button_matches_multilingual_states():
    assert classify_launcher_button("开始游戏") == "start"
    assert classify_launcher_button("開始遊戲") == "start"
    assert classify_launcher_button("Start Game") == "start"
    assert classify_launcher_button("更新游戏") == "update"
    assert classify_launcher_button("Download") == "update"
    assert classify_launcher_button("游戏运行中") == "running"
    assert classify_launcher_button("Running") == "running"
    assert classify_launcher_button("公告 活动详情") is None
    assert classify_launcher_button("") is None


def test_launcher_task_child_session_host_drives_launcher_and_restores_game_spec():
    task, dm, executor, preferred = _make_bare_launcher_task(uses_child_session=True, connected=False)
    clock = iter([float(i) for i in range(40)])
    task.active_time = MagicMock(side_effect=lambda: next(clock, 100.0))
    task._pause_aware_wait = MagicMock()

    configured_specs: list[dict] = []
    launched_calls: list[dict] = []
    clicked_calls: list[dict] = []
    state = {"target": "game", "clicked": False}

    def _call(cmd, **kwargs):
        if cmd == "ping":
            return {"ok": True, "session": 3, "elevated": True}
        if cmd == "configure":
            spec = dict(kwargs["window"])
            configured_specs.append(spec)
            state["target"] = "launcher" if "HYP.exe" in (spec.get("exe") or []) else "game"
            return {"ok": True}
        if cmd == "launch":
            launched_calls.append(dict(kwargs))
            return {"ok": True}
        if cmd == "top_windows":
            if state["clicked"]:
                return {"windows": [{"class": GAME_HWND_CLASS, "title": "PetitPlanet"}]}
            return {"windows": [{"class": "Qt51517QWindowIcon", "title": "Petit Planet"}]}
        if cmd == "window_info":
            if state["target"] == "launcher":
                return {"exists": not state["clicked"], "width": 1280, "height": 720}
            return {"exists": state["clicked"], "width": 1920, "height": 1080}
        if cmd == "front":
            return {"ok": True}
        if cmd == "click":
            clicked_calls.append(dict(kwargs))
            state["clicked"] = True
            return {"ok": True}
        return {"ok": True}

    fake_client = SimpleNamespace(
        call=MagicMock(side_effect=_call),
        try_call=MagicMock(side_effect=_call),
        frame=MagicMock(return_value=np.zeros((720, 1280, 3), dtype=np.uint8)),
        wait_until_reachable=MagicMock(return_value=True),
    )
    dm.child_session_client = MagicMock(return_value=fake_client)
    dm.do_refresh.side_effect = lambda _current=False: setattr(executor.connected, "return_value", True)

    start_box = SimpleNamespace(name="开始游戏", center=lambda: (1077, 632))
    task.ocr = MagicMock(return_value=[start_box])

    gp_uri = "googleplaygames://launch/?pid=2&id=com.HoYoverse.Planet"
    with (
        patch("src.tasks.LauncherTask.resolve_launch_target", return_value=("google_play", gp_uri)),
        patch("src.tasks.LauncherTask.communicate") as mock_comm,
        patch("src.tasks.LauncherTask.og", SimpleNamespace(app=None)),
    ):
        assert task.run() is True

    assert launched_calls == [{"path": gp_uri, "args": ""}]
    assert clicked_calls == [{"x": 1077, "y": 632, "key": "left", "down_time": 0.05}]
    # 最后一次 configure 必须恢复追踪 PetitPlanet.exe
    assert configured_specs[-1]["exe"] == [GAME_EXE]
    assert configured_specs[-1]["hwnd_class"] == GAME_HWND_CLASS
    assert preferred["connected"] is True
    assert preferred["resolution"] == "1920x1080"
    mock_comm.adb_devices.emit.assert_called_once_with(True)


def test_launcher_task_fast_path_syncs_connected_ui_without_relaunching():
    task, dm, _, preferred = _make_bare_launcher_task(connected=True)
    game_win = {
        "hwnd": 300,
        "process": GAME_EXE,
        "hwnd_class": GAME_HWND_CLASS,
        "width": 1920,
        "height": 1080,
        "iconic": False,
    }
    task._find_game_window = MagicMock(return_value=game_win)

    with (
        patch("src.tasks.LauncherTask.execute") as mock_exec,
        patch("src.tasks.LauncherTask.communicate") as mock_comm,
        patch("src.tasks.LauncherTask.og", SimpleNamespace(app=None)),
    ):
        assert task.run() is True

    mock_exec.assert_not_called()
    dm.ensure_capture.assert_not_called()
    assert preferred["connected"] is True
    assert preferred["resolution"] == "1920x1080"
    mock_comm.adb_devices.emit.assert_called_once_with(True)


def test_launcher_task_google_play_full_flow_never_hijacks_device_manager():
    task, dm, executor, preferred = _make_bare_launcher_task(connected=False)
    launcher_win = {
        "hwnd": 200,
        "process": "HYP.exe",
        "hwnd_class": "Qt51517QWindowIcon",
        "width": 1920,
        "height": 1080,
        "iconic": False,
    }
    game_win = {
        "hwnd": 300,
        "process": GAME_EXE,
        "hwnd_class": GAME_HWND_CLASS,
        "width": 1920,
        "height": 1080,
        "iconic": False,
    }

    # 模拟 do_refresh 刷新后 WGC 连接就绪
    def _do_refresh(_current=False):
        executor.connected.return_value = True

    dm.do_refresh.side_effect = _do_refresh

    clock = iter([float(i) for i in range(40)])
    task.active_time = MagicMock(side_effect=lambda: next(clock, 100.0))
    task._pause_aware_wait = MagicMock()

    game_probe = iter([None, None, None, None, game_win, game_win, game_win, game_win])
    task._find_game_window = MagicMock(side_effect=lambda: next(game_probe, game_win))
    task._find_launcher_window = MagicMock(return_value=launcher_win)

    fake_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    update_box = SimpleNamespace(name="更新游戏", center=lambda: (1610, 945))
    start_box = SimpleNamespace(name="开始游戏", center=lambda: (1616, 949))
    ocr_seq = iter([[update_box], [start_box]])
    task.ocr = MagicMock(side_effect=lambda **_: next(ocr_seq, []))

    gp_uri = "googleplaygames://launch/?pid=2&id=com.HoYoverse.Planet"
    with (
        patch("src.tasks.LauncherTask.resolve_launch_target", return_value=("google_play", gp_uri)),
        patch("src.tasks.LauncherTask.execute", return_value=True) as mock_exec,
        patch("src.tasks.LauncherTask.capture_window_client_bgr", return_value=fake_frame),
        patch("src.tasks.LauncherTask.click_window_bg", return_value=True) as mock_bg_click,
        patch("src.tasks.LauncherTask._get_client_size", return_value=(1920, 1080)),
        patch("src.tasks.LauncherTask.communicate") as mock_comm,
        patch("src.tasks.LauncherTask.og", SimpleNamespace(app=None)),
    ):
        assert task.run() is True

    mock_exec.assert_called_once_with(gp_uri)
    # 启动器阶段全程不调用 ensure_capture 劫持 DeviceManager，彻底杜绝 Game Exited 误报
    dm.ensure_capture.assert_not_called()
    # 依次纯后台点击「更新游戏」和「开始游戏」
    assert [call.args for call in mock_bg_click.call_args_list] == [
        (200, 1610, 945),
        (200, 1616, 949),
    ]
    # 游戏稳定后通过标准 do_refresh 绑定并同步刷新 UI 连接状态
    dm.do_refresh.assert_called_once_with(True)
    assert preferred["connected"] is True
    assert preferred["resolution"] == "1920x1080"
    mock_comm.adb_devices.emit.assert_called_once_with(True)


def test_launcher_task_scales_box_coords_when_frame_and_client_sizes_differ():
    task, _, _, _ = _make_bare_launcher_task()
    box = SimpleNamespace(name="开始游戏", center=lambda: (800, 450))
    with (
        patch("src.tasks.LauncherTask._get_client_size", return_value=(1920, 1080)),
        patch("src.tasks.LauncherTask.click_window_bg", return_value=True) as mock_bg_click,
    ):
        task._click_launcher_box({"hwnd": 200}, box, frame_shape=(540, 960))
    mock_bg_click.assert_called_once_with(200, 1600, 900)


def test_launcher_task_upgrades_fallback_bitblt_back_to_wgc():
    class BitBltCaptureMethod:
        pass

    class WindowsGraphicsCaptureMethod:
        pass

    task, dm, _, preferred = _make_bare_launcher_task(connected=True)
    dm.get_preferred_capture = MagicMock(return_value="WGC")
    dm.capture_method = BitBltCaptureMethod()

    def _upgrade(_current=False):
        dm.capture_method = WindowsGraphicsCaptureMethod()

    dm.do_refresh.side_effect = _upgrade
    game_win = {
        "hwnd": 300,
        "process": GAME_EXE,
        "hwnd_class": GAME_HWND_CLASS,
        "width": 1920,
        "height": 1080,
        "iconic": False,
    }
    task._find_game_window = MagicMock(return_value=game_win)
    task._pause_aware_wait = MagicMock()

    with (
        patch("src.tasks.LauncherTask.communicate") as mock_comm,
        patch("src.tasks.LauncherTask.og", SimpleNamespace(app=None)),
    ):
        assert task.run() is True

    dm.do_refresh.assert_called_once_with(True)
    assert type(dm.capture_method).__name__ == "WindowsGraphicsCaptureMethod"
    assert preferred["connected"] is True
    mock_comm.adb_devices.emit.assert_called_once_with(True)


def test_launcher_task_preflight_guard_prevents_pynput_deadlock_before_launch():
    task, _, executor, _ = _make_bare_launcher_task(in_child_session=True, connected=False)
    orig_next_frame = MagicMock(return_value="real_frame")
    executor.next_frame = orig_next_frame
    executor.can_capture = MagicMock(return_value=False)
    executor.current_task = task

    task._install_preflight_guard()
    # 当 LauncherTask 正在启动前且捕获未就绪时，直接返回 None 绕开 Pynput should_capture() 死锁
    assert executor.next_frame(time_out=4) is None
    orig_next_frame.assert_not_called()

    # 其他任务运行或捕获就绪后，完整透传原始 next_frame
    executor.current_task = object()
    assert executor.next_frame(time_out=4) == "real_frame"
    orig_next_frame.assert_called_once_with(time_out=4)

    executor.current_task = task
    executor.can_capture.return_value = True
    assert executor.next_frame(time_out=4) == "real_frame"


def test_launcher_task_recovers_oversized_window_and_unpauses_executor():
    task, dm, executor, _ = _make_bare_launcher_task(in_child_session=True, connected=True)
    dm.hwnd_window.hwnd = 197776
    dm.hwnd_window.pos_valid = False
    dm.hwnd_window.width = 1920
    dm.hwnd_window.height = 1080

    def _resize(candidates):
        assert (1600, 900) in candidates
        dm.hwnd_window.width = 1600
        dm.hwnd_window.height = 900
        dm.hwnd_window.pos_valid = True
        return True

    dm.hwnd_window.try_resize_to = MagicMock(side_effect=_resize)
    executor.config = {"supported_resolution": {"resize_to": [(1920, 1080), (1600, 900), (1280, 720)]}}
    executor.paused = True
    executor.start = MagicMock()

    with patch("src.tasks.LauncherTask.win32gui.IsIconic", return_value=False):
        task._recover_oversized_window()

    dm.hwnd_window.try_resize_to.assert_called_once_with([(1920, 1080), (1600, 900), (1280, 720)])
    assert dm.hwnd_window.pos_valid is True
    executor.start.assert_called_once()


def test_launcher_task_times_out_cleanly_when_launcher_never_starts_game():
    task, dm, _, _ = _make_bare_launcher_task(connected=False)
    launcher_win = {
        "hwnd": 200,
        "process": "HYP.exe",
        "hwnd_class": "Qt51517QWindowIcon",
        "width": 1920,
        "height": 1080,
        "iconic": False,
    }
    task._find_game_window = MagicMock(return_value=None)
    task._find_launcher_window = MagicMock(return_value=launcher_win)
    task._pause_aware_wait = MagicMock()
    task.ocr = MagicMock(return_value=[])
    clock = iter([0.0, 0.1, 0.2, 500.0, 500.0])
    task.active_time = MagicMock(side_effect=lambda: next(clock, 500.0))

    fake_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    with (
        patch("src.tasks.LauncherTask.resolve_launch_target", return_value=("launcher", r"X:\Fake\launcher.exe")),
        patch("src.tasks.LauncherTask.execute", return_value=True),
        patch("src.tasks.LauncherTask.capture_window_client_bgr", return_value=fake_frame),
        pytest.raises(TaskDisabledException),
    ):
        task.run()

    dm.ensure_capture.assert_not_called()
