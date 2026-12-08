"""PPInteraction 交互层单元测试（纯模拟 Win32 调用，零真实桌面副作用）。"""

from ctypes import wintypes
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import win32con

from src.interaction.mouse_blocker import _LLMHF_INJECTED, _MSLLHOOKSTRUCT, MouseInputBlocker
from src.interaction.pp_interaction import PPInteraction
from src.interaction.window import make_key_lparam, make_lparam


def _make_interaction():
    capture = SimpleNamespace(
        width=1920,
        height=1080,
        get_abs_cords=lambda x, y: (320 + int(x), 277 + int(y)),
    )
    hwnd_window = SimpleNamespace(
        hwnd=123456,
        top_hwnd=123456,
        visible_monitors=[],
        hwnds=[],
        is_foreground=lambda: False,
        get_top_window_cords=lambda x, y: (x, y),
    )
    pp = PPInteraction(capture, hwnd_window)
    pp._mouse_blocker = MagicMock()
    pp._mouse_blocker.start.return_value = True
    pp._mouse_blocker.consume_accum_delta.return_value = (0, 0)
    pp.yield_user_input = False
    pp.check_clickable_work_area = False
    return pp


def test_make_lparam_packs_xy():
    assert make_lparam(1832, 896) == (896 << 16) | 1832


def test_make_key_lparam_flags():
    esc_down = make_key_lparam(win32con.VK_ESCAPE, is_up=False)
    esc_up = make_key_lparam(win32con.VK_ESCAPE, is_up=True)
    assert esc_down & 0xFFFF == 1
    assert (esc_down >> 30) & 0b11 == 0
    assert (esc_up >> 30) & 0b11 == 0b11
    # 方向键是扩展键，bit 24 应为 1
    right_down = make_key_lparam(win32con.VK_RIGHT, is_up=False)
    assert (right_down >> 24) & 1 == 1


def test_mouse_blocker_allows_injected_accumulates_motion_and_respects_lease():
    blocker = MouseInputBlocker()
    blocker._held_buttons = {win32con.VK_LBUTTON}
    blocker.set_expected_cursor(500, 400)

    # 脚本自身注入事件放行，并更新锚点不污染用户位移累计
    injected = _MSLLHOOKSTRUCT(pt=wintypes.POINT(600, 450), flags=_LLMHF_INJECTED)
    assert blocker._should_block(win32con.WM_MOUSEMOVE, injected) is False
    assert blocker.consume_accum_delta() == (0, 0)

    # 物理移动拦截，并相对于最新锚点 (600, 450) 累计位移 (+15, -10)
    physical_move = _MSLLHOOKSTRUCT(pt=wintypes.POINT(615, 440), flags=0)
    assert blocker._should_block(win32con.WM_MOUSEMOVE, physical_move) is True
    assert blocker.consume_accum_delta() == (15, -10)

    # 拦截前已按下的左键抬起必须放行一次，之后恢复拦截
    physical_up = _MSLLHOOKSTRUCT(flags=0)
    assert blocker._should_block(win32con.WM_LBUTTONUP, physical_up) is False
    assert blocker._should_block(win32con.WM_LBUTTONUP, physical_up) is True

    # 租约过期后自动放行，避免异常卡死物理鼠标
    blocker._lease_deadline = 1.0
    with patch("src.interaction.mouse_blocker.time.monotonic", return_value=2.0):
        assert blocker._should_block(win32con.WM_MOUSEMOVE, physical_move) is False


def test_bg_click_borrows_and_restores_cursor_with_motion_replay():
    pp = _make_interaction()
    pp._mouse_blocker.consume_accum_delta.return_value = (25, -15)
    sent_msgs = []
    cursor_moves = []

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.get_cursor_pos", return_value=(100, 200)),
        patch("src.interaction.pp_interaction.set_cursor_pos", side_effect=lambda x, y: cursor_moves.append((x, y))),
        patch("src.interaction.pp_interaction.clamp_to_virtual_screen", side_effect=lambda x, y: (x, y)),
        patch("src.interaction.pp_interaction.client_to_screen", side_effect=lambda h, x, y: (320 + x, 277 + y)),
        patch(
            "src.interaction.pp_interaction.send_window_message",
            side_effect=lambda h, m, w=0, l=0, **kw: sent_msgs.append((m, w, l)) or True,
        ),
        patch("src.interaction.pp_interaction.unclip_cursor_if_background") as mock_unclip,
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        pp.click(1832, 896)

    # 还原位置 = saved (100, 200) + accum_delta (25, -15) = (125, 185)
    assert cursor_moves == [(2152, 1173), (125, 185)]
    assert [m for m, _, _ in sent_msgs] == [
        win32con.WM_MOUSEMOVE,
        win32con.WM_LBUTTONDOWN,
        win32con.WM_LBUTTONUP,
    ]
    assert pp._mouse_blocker.start.call_count == 1
    assert pp._mouse_blocker.stop.call_count == 1
    mock_unclip.assert_called_once()


def test_bg_click_skips_when_outside_clickable_work_area():
    pp = _make_interaction()
    pp.check_clickable_work_area = True

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.is_foreground", return_value=False),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.client_to_screen", return_value=(500, 1590)),
        patch("src.interaction.pp_interaction.is_screen_point_clickable", return_value=False),
        patch("src.interaction.pp_interaction.send_window_message") as mock_send,
    ):
        pp.click(180, 1313)

    mock_send.assert_not_called()


def test_bg_click_without_move_does_not_touch_cursor():
    pp = _make_interaction()
    posted = []

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.set_cursor_pos") as mock_set_cursor,
        patch("src.interaction.pp_interaction.client_to_screen", return_value=(1280, 817)),
        patch(
            "src.interaction.pp_interaction.post_window_message",
            side_effect=lambda h, m, w=0, l=0: posted.append(m) or True,
        ),
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        pp.click(-1, -1, move=False)

    mock_set_cursor.assert_not_called()
    assert posted == [win32con.WM_MOUSEMOVE, win32con.WM_LBUTTONDOWN, win32con.WM_LBUTTONUP]


def test_scroll_sends_screen_coords_in_wm_mousewheel():
    pp = _make_interaction()
    wheel_lparams = []

    def fake_send(_h, msg, _w=0, lparam=0, **_kw):
        if msg == win32con.WM_MOUSEWHEEL:
            wheel_lparams.append(lparam)
        return True

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.get_cursor_pos", return_value=(10, 20)),
        patch("src.interaction.pp_interaction.set_cursor_pos"),
        patch("src.interaction.pp_interaction.client_to_screen", return_value=(1280, 817)),
        patch("src.interaction.pp_interaction.send_window_message", side_effect=fake_send),
        patch("src.interaction.pp_interaction.unclip_cursor_if_background"),
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        pp.scroll(960, 540, -3)

    assert len(wheel_lparams) == 3
    assert all(lp == make_lparam(1280, 817) for lp in wheel_lparams)


def test_operate_nested_restores_cursor_once():
    pp = _make_interaction()
    cursor_moves = []

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.get_cursor_pos", return_value=(50, 60)),
        patch("src.interaction.pp_interaction.set_cursor_pos", side_effect=lambda x, y: cursor_moves.append((x, y))),
        patch("src.interaction.pp_interaction.client_to_screen", side_effect=lambda h, x, y: (320 + x, 277 + y)),
        patch("src.interaction.pp_interaction.send_window_message", return_value=True),
        patch("src.interaction.pp_interaction.unclip_cursor_if_background"),
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        pp.operate(lambda: (pp.click(100, 100), pp.click(200, 200)))

    assert cursor_moves == [(420, 377), (520, 477), (50, 60)]
    assert pp._mouse_blocker.start.call_count == 1
    assert pp._mouse_blocker.stop.call_count == 1


@pytest.mark.parametrize("foreground", [False, True])
def test_raw_keyboard_never_changes_foreground(foreground):
    pp = _make_interaction()
    with (
        patch.object(pp, "_target_hwnd", return_value=123456),
        patch("src.interaction.pp_interaction.is_foreground", return_value=foreground),
        patch("src.interaction.pp_interaction.send_scancode_key", return_value=True) as send,
        patch("src.interaction.window.activate_window") as activate,
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        assert pp.send_key_up("esc") is False
        assert pp.send_key("esc", restore_focus=True) is foreground
    assert send.call_count == (2 if foreground else 0)
    activate.assert_not_called()


def test_move_relative_alias_forwards_to_move_mouse_relative():
    pp = _make_interaction()
    with patch.object(pp, "move_mouse_relative", return_value=True) as mock_rel:
        assert pp.move_relative(12, -8) is True
    mock_rel.assert_called_once_with(12, -8, steps=1, delay=0.0, activate=True)


@pytest.mark.parametrize("foreground", [False, True])
@pytest.mark.parametrize("fail_input", [False, True])
def test_camera_only_sends_when_user_has_selected_game(foreground, fail_input):
    pp = _make_interaction()
    with (
        patch.object(pp, "_target_hwnd", return_value=123456),
        patch("src.interaction.pp_interaction.is_foreground", return_value=foreground),
        patch("src.interaction.pp_interaction.send_mouse_relative", return_value=True,
              side_effect=RuntimeError("input failed") if fail_input else None) as move,
        patch("src.interaction.window.activate_window") as activate,
        patch("src.interaction.pp_interaction.set_cursor_pos") as cursor,
    ):
        if foreground and fail_input:
            with pytest.raises(RuntimeError, match="input failed"):
                pp.move_mouse_relative(12, -8)
        else:
            assert pp.move_mouse_relative(12, -8) is foreground
    assert move.call_count == int(foreground)
    activate.assert_not_called()
    cursor.assert_not_called()


def test_release_all_clears_held_keys_and_mouse():
    pp = _make_interaction()
    pp._pressed_fg_vks[ord("W")] = 1
    pp._pressed_bg_vks[win32con.VK_ESCAPE] = 1
    pp._held_mouse_buttons["left"] = make_lparam(960, 540)

    fg_released = []
    bg_posted = []
    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch(
            "src.interaction.pp_interaction.send_scancode_key",
            side_effect=lambda vk, is_up=False: fg_released.append((vk, is_up)) or True,
        ),
        patch(
            "src.interaction.pp_interaction.post_window_message",
            side_effect=lambda h, m, w=0, l=0: bg_posted.append((m, w)) or True,
        ),
        patch("src.interaction.pp_interaction.unclip_cursor_if_background"),
    ):
        pp.release_all()

    assert fg_released == [(ord("W"), True)]
    assert (win32con.WM_KEYUP, win32con.VK_ESCAPE) in bg_posted
    assert (win32con.WM_LBUTTONUP, 0) in bg_posted
    assert not pp._pressed_fg_vks
    assert not pp._pressed_bg_vks
    assert not pp._held_mouse_buttons
