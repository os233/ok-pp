"""Windows 游戏窗口查找、前台激活、DPI 感知坐标与底层消息工具。"""

from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import time

import psutil
import win32api
import win32con
import win32gui

from ok.util.logger import Logger

logger = Logger.get_logger(__name__)

# Win32 常量
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
_MAPVK_VK_TO_VSC_EX = 4
_SMTO_NORMAL = 0x0000
_ERROR_TIMEOUT = 1460
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_SCANCODE = 0x0008
_MOUSEEVENTF_MOVE = 0x0001
_INPUT_MOUSE = 0
_INPUT_KEYBOARD = 1

# Windows MapVirtualKeyW(MAPVK_VK_TO_VSC_EX) 对方向键/导航键不返回 0xE0 前缀，
# 必须显式标为扩展键，否则 SendInput 会把它们发成数字小键盘键
_EXTENDED_VKS = {
    win32con.VK_PRIOR,
    win32con.VK_NEXT,
    win32con.VK_END,
    win32con.VK_HOME,
    win32con.VK_LEFT,
    win32con.VK_UP,
    win32con.VK_RIGHT,
    win32con.VK_DOWN,
    win32con.VK_INSERT,
    win32con.VK_DELETE,
    win32con.VK_LWIN,
    win32con.VK_RWIN,
    win32con.VK_APPS,
    win32con.VK_DIVIDE,
    win32con.VK_NUMLOCK,
    win32con.VK_RCONTROL,
    win32con.VK_RMENU,
}

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("_pad", ctypes.c_byte * 32),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


def _configure_win32_apis() -> None:
    """显式声明 ctypes 参数与返回类型，避免 64 位句柄/指针截断。"""
    _kernel32.GetCurrentThreadId.argtypes = []
    _kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.BringWindowToTop.argtypes = [wintypes.HWND]
    _user32.BringWindowToTop.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    _user32.AttachThreadInput.restype = wintypes.BOOL
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetClientRect.restype = wintypes.BOOL
    _user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    _user32.ClientToScreen.restype = wintypes.BOOL
    _user32.GetClipCursor.argtypes = [ctypes.POINTER(wintypes.RECT)]
    _user32.GetClipCursor.restype = wintypes.BOOL
    _user32.ClipCursor.argtypes = [ctypes.POINTER(wintypes.RECT)]
    _user32.ClipCursor.restype = wintypes.BOOL
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL
    _user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    _user32.SetCursorPos.restype = wintypes.BOOL
    _user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    _user32.MapVirtualKeyW.restype = wintypes.UINT
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    _user32.SendMessageTimeoutW.restype = ctypes.c_size_t
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT
    if hasattr(_user32, "SetThreadDpiAwarenessContext"):
        _user32.SetThreadDpiAwarenessContext.argtypes = [wintypes.HANDLE]
        _user32.SetThreadDpiAwarenessContext.restype = wintypes.HANDLE


_configure_win32_apis()


@contextmanager
def per_monitor_dpi():
    """在块内切换当前线程为 Per-Monitor DPI V2 感知，保证坐标为物理像素。"""
    prev = None
    if hasattr(_user32, "SetThreadDpiAwarenessContext"):
        try:
            prev = _user32.SetThreadDpiAwarenessContext(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        except Exception:
            prev = None
    try:
        yield
    finally:
        if prev:
            try:
                _user32.SetThreadDpiAwarenessContext(prev)
            except Exception:
                pass


def is_valid_window(hwnd: int) -> bool:
    """判断窗口句柄是否仍有效。"""
    return bool(hwnd and _user32.IsWindow(hwnd))


def is_foreground(hwnd: int) -> bool:
    """判断目标窗口是否处于系统前台。"""
    return bool(hwnd and _user32.IsWindow(hwnd) and int(_user32.GetForegroundWindow() or 0) == int(hwnd))


def get_cursor_pos() -> tuple[int, int]:
    """读取物理屏幕像素坐标下的当前光标位置。"""
    with per_monitor_dpi():
        pt = wintypes.POINT()
        if _user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    return win32api.GetCursorPos()


def set_cursor_pos(x: int, y: int) -> bool:
    """在物理像素坐标系下移动系统光标。"""
    with per_monitor_dpi():
        return bool(_user32.SetCursorPos(int(x), int(y)))


def client_to_screen(hwnd: int, x: int, y: int) -> tuple[int, int]:
    """将窗口客户区物理像素坐标转换为屏幕物理像素坐标。"""
    with per_monitor_dpi():
        pt = wintypes.POINT(int(x), int(y))
        if _user32.ClientToScreen(hwnd, ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    return win32gui.ClientToScreen(hwnd, (int(x), int(y)))


def make_lparam(x: int, y: int) -> int:
    """打包坐标为 Win32 LPARAM（低 16 位 X，高 16 位 Y）。"""
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def make_key_lparam(vk_code: int, *, is_up: bool = False, alt_down: bool = False) -> int:
    """生成带准确扫描码与扩展键标志位的键盘消息 LPARAM。"""
    vk = int(vk_code)
    scan_ex = int(_user32.MapVirtualKeyW(vk, _MAPVK_VK_TO_VSC_EX))
    scan = scan_ex & 0xFF
    extended = 1 if (vk in _EXTENDED_VKS or (scan_ex >> 8) in (0xE0, 0xE1)) else 0
    lparam = 1 | (scan << 16) | (extended << 24)
    if alt_down:
        lparam |= 1 << 29
    if is_up:
        lparam |= (1 << 30) | (1 << 31)
    return lparam


def send_window_message(
    hwnd: int,
    msg: int,
    wparam: int = 0,
    lparam: int = 0,
    *,
    timeout_ms: int = 1000,
    allow_post_fallback: bool = True,
) -> bool:
    """使用 SendMessageTimeoutW 同步发送窗口消息，超时时可选降级为 PostMessageW。"""
    if not is_valid_window(hwnd):
        return False
    result = ctypes.c_size_t(0)
    ctypes.set_last_error(0)
    ok = _user32.SendMessageTimeoutW(
        hwnd,
        msg,
        wparam,
        lparam,
        _SMTO_NORMAL,
        timeout_ms,
        ctypes.byref(result),
    )
    if ok:
        return True
    err = ctypes.get_last_error()
    if allow_post_fallback and err in (0, _ERROR_TIMEOUT) and is_valid_window(hwnd):
        return bool(_user32.PostMessageW(hwnd, msg, wparam, lparam))
    logger.warning(f"SendMessageTimeoutW 失败: hwnd={hwnd} msg={msg:#x} err={err}")
    return False


def post_window_message(hwnd: int, msg: int, wparam: int = 0, lparam: int = 0) -> bool:
    """异步投递窗口消息（PostMessageW）。"""
    if not is_valid_window(hwnd):
        return False
    return bool(_user32.PostMessageW(hwnd, msg, wparam, lparam))


def wake_background_window(hwnd: int, *, settle: float = 0.015) -> bool:
    """在不抢占系统前台焦点的前提下，向后台 Unity 窗口补发激活与焦点通知。"""
    if not is_valid_window(hwnd) or _user32.IsIconic(hwnd):
        return False
    if is_foreground(hwnd):
        return True
    if not send_window_message(hwnd, win32con.WM_ACTIVATE, win32con.WA_ACTIVE, 0, allow_post_fallback=True):
        return False
    send_window_message(hwnd, win32con.WM_SETFOCUS, 0, 0, allow_post_fallback=True)
    if settle > 0:
        time.sleep(settle)
    return True


def unclip_cursor_if_background(hwnd: int, restore_pos: tuple[int, int] | None = None) -> bool:
    """若游戏在后台被唤醒后擅自调用 ClipCursor 锁定鼠标，则立即解除并恢复光标。"""
    if is_foreground(hwnd):
        return False
    try:
        with per_monitor_dpi():
            rect = wintypes.RECT()
            if not _user32.GetClipCursor(ctypes.byref(rect)):
                return False
            sx = win32api.GetSystemMetrics(0)
            sy = win32api.GetSystemMetrics(1)
            is_clipped = (rect.right - rect.left) < sx or (rect.bottom - rect.top) < sy
            if is_clipped:
                _user32.ClipCursor(None)
                if restore_pos is not None:
                    _user32.SetCursorPos(int(restore_pos[0]), int(restore_pos[1]))
                return True
    except Exception:
        pass
    return False


def activate_window(hwnd: int, *, timeout: float = 1.0) -> bool:
    """可靠地将目标窗口置于系统前台（结合 AttachThreadInput 与单发 Alt-UP 解锁）。"""
    if not is_valid_window(hwnd):
        return False
    if is_foreground(hwnd):
        return True

    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.12)
    elif not _user32.IsWindowVisible(hwnd):
        _user32.ShowWindow(hwnd, win32con.SW_SHOW)
        time.sleep(0.08)

    if _user32.SetForegroundWindow(hwnd) and is_foreground(hwnd):
        return True

    # 通过 AttachThreadInput 借用当前前台线程输入队列完成切焦
    cur_tid = int(_kernel32.GetCurrentThreadId())
    fg_hwnd = int(_user32.GetForegroundWindow() or 0)
    fg_tid = int(_user32.GetWindowThreadProcessId(fg_hwnd, None)) if fg_hwnd else 0
    target_tid = int(_user32.GetWindowThreadProcessId(hwnd, None))
    attached: list[int] = []
    try:
        for tid in dict.fromkeys((fg_tid, target_tid)):
            if tid and tid != cur_tid and _user32.AttachThreadInput(cur_tid, tid, True):
                attached.append(tid)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
    finally:
        for tid in reversed(attached):
            _user32.AttachThreadInput(cur_tid, tid, False)

    if not is_foreground(hwnd):
        # 兜底：单发 Alt 抬起解锁 Windows 前台锁定，不打开菜单栏
        send_scancode_key(win32con.VK_MENU, is_up=True)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)

    deadline = time.monotonic() + max(0.0, timeout)
    while not is_foreground(hwnd) and time.monotonic() < deadline:
        time.sleep(0.02)
    return is_foreground(hwnd)


def send_mouse_relative(dx: int, dy: int, *, steps: int = 1, delay: float = 0.005) -> bool:
    """通过 SendInput 发送相对鼠标位移（适用于 3D 视角转向与瞄准）。"""
    total_steps = max(1, int(steps))
    base_dx, rem_dx = divmod(abs(int(dx)), total_steps)
    base_dy, rem_dy = divmod(abs(int(dy)), total_steps)
    sign_x = 1 if dx >= 0 else -1
    sign_y = 1 if dy >= 0 else -1

    ok = True
    for i in range(total_steps):
        step_dx = sign_x * (base_dx + (1 if i < rem_dx else 0))
        step_dy = sign_y * (base_dy + (1 if i < rem_dy else 0))
        if step_dx == 0 and step_dy == 0:
            continue
        inp = _INPUT(
            type=_INPUT_MOUSE,
            u=_INPUT_UNION(mi=_MOUSEINPUT(dx=step_dx, dy=step_dy, mouseData=0, dwFlags=_MOUSEEVENTF_MOVE)),
        )
        if _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) != 1:
            ok = False
        if delay > 0 and i + 1 < total_steps:
            time.sleep(delay)
    return ok


def send_scancode_key(vk_code: int, *, is_up: bool = False) -> bool:
    """使用 SendInput 发送带硬件扫描码的键盘事件（兼容 Unity New Input System）。"""
    vk = int(vk_code)
    scan_ex = int(_user32.MapVirtualKeyW(vk, _MAPVK_VK_TO_VSC_EX))
    scan = scan_ex & 0xFF
    extended = vk in _EXTENDED_VKS or (scan_ex >> 8) in (0xE0, 0xE1)

    flags = _KEYEVENTF_SCANCODE if scan else 0
    if extended:
        flags |= _KEYEVENTF_EXTENDEDKEY
    if is_up:
        flags |= _KEYEVENTF_KEYUP

    ki = _KEYBDINPUT(
        wVk=0 if scan else vk,
        wScan=scan,
        dwFlags=flags,
    )
    inp = _INPUT(type=_INPUT_KEYBOARD, u=_INPUT_UNION(ki=ki))
    return _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) == 1


def find_game_hwnd(
    exe_names: tuple[str, ...] | list[str] | str,
    hwnd_classes: tuple[str, ...] | list[str] | str = ("UnityWndClass",),
    *,
    preferred_hwnd: int | None = None,
) -> int:
    """使用 ctypes 安全枚举可见顶层窗口，返回最匹配的游戏窗口句柄。"""
    if isinstance(exe_names, str):
        exe_set = {exe_names.casefold()}
    else:
        exe_set = {str(n).casefold() for n in exe_names if n}

    if isinstance(hwnd_classes, str):
        class_set = {hwnd_classes}
    else:
        class_set = {str(c) for c in hwnd_classes if c}

    if not exe_set and not class_set:
        return 0

    candidates: list[tuple[bool, bool, int, int]] = []
    fg = int(_user32.GetForegroundWindow() or 0)
    enum_proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _collect(hwnd: int, _lparam: int) -> bool:
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            if class_set:
                buf = ctypes.create_unicode_buffer(256)
                _user32.GetClassNameW(hwnd, buf, 256)
                if buf.value not in class_set:
                    return True
            if exe_set:
                pid = wintypes.DWORD()
                _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if psutil.Process(pid.value).name().casefold() not in exe_set:
                    return True
            rc = wintypes.RECT()
            _user32.GetWindowRect(hwnd, ctypes.byref(rc))
            area = max(0, rc.right - rc.left) * max(0, rc.bottom - rc.top)
            candidates.append((hwnd == preferred_hwnd, hwnd == fg, area, int(hwnd)))
        except Exception:
            pass
        return True

    _user32.EnumWindows(enum_proc_t(_collect), 0)
    return max(candidates)[-1] if candidates else 0
