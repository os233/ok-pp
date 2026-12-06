"""低级物理鼠标拦截钩子（WH_MOUSE_LL）。

参考 ok-nte 的 MouseInputBlocker 设计：在后台借用物理光标点击或拖拽期间，
临时阻断用户的物理鼠标输入，避免手部轻触导致点击偏移或误触前台窗口；
同时完全放行脚本自身注入事件、已按住鼠标按键的抬起事件，且不干扰键盘急停热键。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading

import win32con

from ok.util.logger import Logger

logger = Logger.get_logger(__name__)

_WH_MOUSE_LL = 14
_LLMHF_INJECTED = 0x01
_WM_MOUSEHWHEEL = 0x020E
_WM_XBUTTONDOWN = 0x020B
_WM_XBUTTONUP = 0x020C

_BUTTON_UP_VKS = {
    win32con.WM_LBUTTONUP: win32con.VK_LBUTTON,
    win32con.WM_RBUTTONUP: win32con.VK_RBUTTON,
    win32con.WM_MBUTTONUP: win32con.VK_MBUTTON,
}
_ALL_BUTTON_VKS = (*_BUTTON_UP_VKS.values(), win32con.VK_XBUTTON1, win32con.VK_XBUTTON2)
_INTERCEPTED_MESSAGES = {
    win32con.WM_MOUSEMOVE,
    win32con.WM_MOUSEWHEEL,
    _WM_MOUSEHWHEEL,
    win32con.WM_LBUTTONDOWN,
    win32con.WM_LBUTTONUP,
    win32con.WM_RBUTTONDOWN,
    win32con.WM_RBUTTONUP,
    win32con.WM_MBUTTONDOWN,
    win32con.WM_MBUTTONUP,
    _WM_XBUTTONDOWN,
    _WM_XBUTTONUP,
}


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MouseInputBlocker:
    """临时阻断物理鼠标输入而不影响键盘。"""

    START_TIMEOUT = 1.5
    STOP_TIMEOUT = 1.0

    def __init__(self):
        self._lock = threading.RLock()
        self._ready = threading.Event()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._error: Exception | None = None
        self._closed = False
        self._held_buttons: set[int] = set()
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._hook_proc_t = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        self._configure_api()

    def _configure_api(self) -> None:
        self._user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            self._hook_proc_t,
            wintypes.HINSTANCE,
            wintypes.DWORD,
        ]
        self._user32.SetWindowsHookExW.restype = wintypes.HHOOK
        self._user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        self._user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        self._user32.CallNextHookEx.argtypes = [
            wintypes.HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        self._user32.CallNextHookEx.restype = ctypes.c_ssize_t
        self._user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._user32.GetAsyncKeyState.restype = ctypes.c_short
        self._user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        self._user32.PeekMessageW.restype = wintypes.BOOL
        self._user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        ]
        self._user32.GetMessageW.restype = ctypes.c_int
        self._user32.PostThreadMessageW.argtypes = [
            wintypes.DWORD,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        self._user32.PostThreadMessageW.restype = wintypes.BOOL
        self._kernel32.GetCurrentThreadId.argtypes = []
        self._kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    def start(self) -> bool:
        """启动钩子线程；若系统环境不允许安装低级钩子则记录日志并返回 False，不阻塞主流程。"""
        with self._lock:
            if self._closed:
                return False
            if self._thread is not None and self._thread.is_alive():
                return True
            self._ready.clear()
            self._stop_event.clear()
            self._error = None
            self._thread_id = 0
            self._thread = threading.Thread(target=self._worker, daemon=True, name="PPMouseBlock")
            self._thread.start()
            if not self._ready.wait(self.START_TIMEOUT):
                self.stop()
                logger.warning("安装物理鼠标保护钩子超时，降级为无锁借光标")
                return False
            if self._error is not None or not self._thread.is_alive():
                err = self._error
                self.stop()
                logger.warning(f"安装物理鼠标保护钩子失败，降级为无锁借光标: {err}")
                return False
            return True

    def stop(self) -> None:
        """立即释放鼠标拦截并结束消息循环线程。"""
        self._stop_event.set()
        with self._lock:
            thread = self._thread
            if thread is None:
                return
            if thread.is_alive() and self._thread_id:
                self._user32.PostThreadMessageW(self._thread_id, win32con.WM_QUIT, 0, 0)
            thread.join(self.STOP_TIMEOUT)
            self._thread = None

    def close(self) -> None:
        """永久关闭，供 on_destroy 调用。"""
        with self._lock:
            self._closed = True
            self.stop()

    def _should_block(self, message: int, data: _MSLLHOOKSTRUCT) -> bool:
        if self._stop_event.is_set() or (data.flags & _LLMHF_INJECTED):
            return False
        if message not in _INTERCEPTED_MESSAGES:
            return False
        up_vk = _BUTTON_UP_VKS.get(message)
        if message == _WM_XBUTTONUP:
            up_vk = win32con.VK_XBUTTON1 if (data.mouseData >> 16) == 1 else win32con.VK_XBUTTON2
        if up_vk in self._held_buttons:
            # 拦截前已经按下的按键必须放行抬起，防止卡键
            self._held_buttons.remove(up_vk)
            return False
        return True

    def _hook_callback(self, code: int, wparam: int, lparam: int) -> int:
        if code >= 0:
            try:
                data = ctypes.cast(lparam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
                if self._should_block(wparam, data):
                    return 1
            except Exception as err:
                self._error = err
                self._stop_event.set()
        return self._user32.CallNextHookEx(None, code, wparam, lparam)

    def _worker(self) -> None:
        hook = None
        callback = self._hook_proc_t(self._hook_callback)
        try:
            msg = wintypes.MSG()
            self._user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            self._thread_id = int(self._kernel32.GetCurrentThreadId())
            hook = self._user32.SetWindowsHookExW(_WH_MOUSE_LL, callback, None, 0)
            if not hook:
                raise ctypes.WinError(ctypes.get_last_error())
            self._held_buttons = {
                vk for vk in _ALL_BUTTON_VKS if self._user32.GetAsyncKeyState(vk) & 0x8000
            }
            self._ready.set()
            while not self._stop_event.is_set():
                ret = self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
        except Exception as err:
            self._error = err
        finally:
            self._stop_event.set()
            if hook:
                self._user32.UnhookWindowsHookEx(hook)
            self._ready.set()
