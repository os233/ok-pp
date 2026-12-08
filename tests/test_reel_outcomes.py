"""收线状态机以实际渔获提示确认成功，并在退出时释放输入。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

from src.vision.fishing_vision import FishingVision, run_reel_loop


@pytest.mark.parametrize("shape", [(1, 4), (1, 1, 4)])
def test_red_line_accepts_opencv_line_array_layouts(monkeypatch, shape):
    """OpenCV 可能返回 N×4 或 N×1×4；两种布局都必须保留线段坐标。"""
    frame = np.full((240, 320, 3), (80, 120, 80), dtype=np.uint8)
    cv2.line(frame, (50, 40), (230, 160), (40, 40, 245), 2)
    lines = np.array([50, 40, 230, 160], dtype=np.int32).reshape(shape)
    monkeypatch.setattr("src.vision.fishing_vision.cv2.HoughLinesP", lambda *_args, **_kw: lines)
    assert FishingVision.detect_red_line(frame, region=(0, 0, 320, 240)) == (50, 40, 230, 160)


@pytest.mark.parametrize("toast_visible", [False, True])
def test_idle_hud_alone_is_not_evidence_of_a_catch(monkeypatch, toast_visible):
    clock = [0.0]
    adapter = SimpleNamespace(
        window_alive=lambda: True, foreground=lambda: True, buttons=set(),
        mouse_down=MagicMock(return_value=True), release_mouse=MagicMock(),
    )
    adapter.mouse_down.side_effect = lambda _button: (adapter.buttons.add(0), True)[1]
    adapter.release_mouse.side_effect = lambda _button: adapter.buttons.discard(0)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    vision = SimpleNamespace(
        tool_tab_ready=True, rod_action_ready=False,
        is_tool_visible=lambda _frame: clock[0] >= 0.85,
        detect_red_line=lambda *_args, **_kw: None,
    )

    def sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr("src.vision.fishing_vision.score_catch_toast_frame", lambda _frame: float(toast_visible))
    result = run_reel_loop(
        adapter, vision, capture_frame=lambda: frame, sleep_fn=sleep,
        is_stopped=lambda: False, now_fn=lambda: clock[0], reel_timeout=2.0, hdr_guard=False,
    )
    assert result.outcome == ("caught" if toast_visible else "timeout")
    assert not adapter.buttons
    adapter.release_mouse.assert_called_once_with(0)


def test_reel_stops_and_releases_held_button():
    clock = [0.0]
    adapter = SimpleNamespace(
        window_alive=lambda: True, foreground=lambda: True, buttons=set(),
        mouse_down=MagicMock(return_value=True), release_mouse=MagicMock(),
    )
    adapter.mouse_down.side_effect = lambda _button: (adapter.buttons.add(0), True)[1]
    adapter.release_mouse.side_effect = lambda _button: adapter.buttons.discard(0)

    def sleep(seconds):
        clock[0] += seconds

    vision = SimpleNamespace(tool_tab_ready=False, rod_action_ready=False)
    result = run_reel_loop(
        adapter, vision, capture_frame=lambda: np.zeros((720, 1280, 3), dtype=np.uint8),
        sleep_fn=sleep, is_stopped=lambda: clock[0] >= 0.1, now_fn=lambda: clock[0], hdr_guard=False,
    )
    assert result.outcome == "stopped"
    assert not adapter.buttons
