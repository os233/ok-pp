"""PPInteraction 交互层单元测试（纯模拟 Win32 调用，无需启动游戏）。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import win32con

from src.interaction.mouse_blocker import MouseInputBlocker, _LLMHF_INJECTED, _MSLLHOOKSTRUCT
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


def test_mouse_blocker_allows_injected_and_held_button_up():
    blocker = MouseInputBlocker()
    blocker._held_buttons = {win32con.VK_LBUTTON}

    # 脚本自身注入事件放行
    injected = _MSLLHOOKSTRUCT(flags=_LLMHF_INJECTED)
    assert blocker._should_block(win32con.WM_MOUSEMOVE, injected) is False

    # 物理移动拦截
    physical = _MSLLHOOKSTRUCT(flags=0)
    assert blocker._should_block(win32con.WM_MOUSEMOVE, physical) is True

    # 拦截前已按下的左键抬起必须放行一次，之后恢复拦截
    assert blocker._should_block(win32con.WM_LBUTTONUP, physical) is False
    assert blocker._should_block(win32con.WM_LBUTTONUP, physical) is True


def test_bg_click_borrows_and_restores_cursor():
    pp = _make_interaction()
    sent_msgs = []
    cursor_moves = []

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.wake_background_window", return_value=True),
        patch("src.interaction.pp_interaction.get_cursor_pos", return_value=(100, 200)),
        patch("src.interaction.pp_interaction.set_cursor_pos", side_effect=lambda x, y: cursor_moves.append((x, y))),
        patch("src.interaction.pp_interaction.client_to_screen", side_effect=lambda h, x, y: (320 + x, 277 + y)),
        patch(
            "src.interaction.pp_interaction.send_window_message",
            side_effect=lambda h, m, w=0, l=0, **kw: sent_msgs.append((m, w, l)) or True,
        ),
        patch("src.interaction.pp_interaction.unclip_cursor_if_background") as mock_unclip,
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        pp.click(1832, 896)

    assert cursor_moves == [(2152, 1173), (100, 200)]
    assert [m for m, _, _ in sent_msgs] == [
        win32con.WM_MOUSEMOVE,
        win32con.WM_LBUTTONDOWN,
        win32con.WM_LBUTTONUP,
    ]
    assert pp._mouse_blocker.start.call_count == 1
    assert pp._mouse_blocker.stop.call_count == 1
    mock_unclip.assert_called_once()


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


def test_foreground_keyboard_paired_release_and_restore_focus():
    pp = _make_interaction()
    events = []

    with (
        patch("src.interaction.pp_interaction.is_valid_window", return_value=True),
        patch("src.interaction.pp_interaction.is_foreground", side_effect=[False, False, True, True]),
        patch("src.interaction.pp_interaction.activate_window", return_value=True) as mock_activate,
        patch(
            "src.interaction.pp_interaction.send_scancode_key",
            side_effect=lambda vk, is_up=False: events.append((vk, is_up)) or True,
        ),
        patch("win32gui.GetForegroundWindow", return_value=99999),
        patch("src.interaction.pp_interaction.time.sleep"),
    ):
        # 未按下的键直接抬起应被配对保护拦截
        assert pp.send_key_up("esc") is False
        assert events == []

        assert pp.send_key("esc", restore_focus=True) is True

    assert events == [(win32con.VK_ESCAPE, False), (win32con.VK_ESCAPE, True)]
    # 第一次切游戏窗口，第二次切回原窗口 99999
    assert [c.args[0] for c in mock_activate.call_args_list] == [123456, 99999]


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
