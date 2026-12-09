"""《星布谷地》安全关闭游戏任务（三模式后台与 ChildSession 兼容）。"""

from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes
from typing import Any

from qfluentwidgets import FluentIcon

from src.config import GAME_HWND_CLASS
from src.tasks.BasePPTask import BasePPTask

GROUP_GAME_LIFECYCLE = "游戏启停"

CLOSE_MODE_FORCE = "正常关闭，超时强退（推荐）"
CLOSE_MODE_GRACEFUL = "仅正常关闭"

WM_CLOSE = 0x0010
PROCESS_TERMINATE = 0x0001
PROCESS_SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0x00000000

ALLOWED_CLASSES = {GAME_HWND_CLASS, "UnrealWindow"}
TITLE_PATTERN = re.compile(r"\s*(Petit\s*Planet|星布谷地)\s*", re.IGNORECASE)


def _is_process_alive(kernel32: Any, pid: int) -> bool:
    handle = kernel32.OpenProcess(PROCESS_SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) != WAIT_OBJECT_0
    finally:
        kernel32.CloseHandle(handle)


def _terminate_process(kernel32: Any, pid: int) -> bool:
    handle = kernel32.OpenProcess(PROCESS_TERMINATE | PROCESS_SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        if not kernel32.TerminateProcess(handle, 0):
            return False
        kernel32.WaitForSingleObject(handle, 3000)
        return True
    finally:
        kernel32.CloseHandle(handle)


class CloseGameTask(BasePPTask):
    """安全关闭当前已连接的《星布谷地》游戏窗口，支持超时强制结束与 ChildSession 转发。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "关闭游戏"
        self.description = "正常向《星布谷地》窗口发送关闭请求，可选超时后自动强退进程（常放在日常队列末尾）"
        self.group_name = GROUP_GAME_LIFECYCLE
        self.group_icon = FluentIcon.POWER_BUTTON
        self.icon = FluentIcon.POWER_BUTTON
        self.default_config.update(
            {
                "关闭方式": CLOSE_MODE_FORCE,
                "等待正常退出(秒)": 6,
            }
        )
        self.config_description.update(
            {
                "关闭方式": "优先正常请求游戏窗口退出；若超时未关闭且选择推荐模式则强制结束进程",
                "等待正常退出(秒)": "发送关闭信号后等待游戏自然退出的最长秒数（1~20）",
            }
        )
        self.config_type["关闭方式"] = {
            "type": "drop_down",
            "options": [CLOSE_MODE_FORCE, CLOSE_MODE_GRACEFUL],
        }

    def _close_child_session_game(self, dm: Any, *, graceful_wait: float) -> bool:
        client = dm.child_session_client()
        if client.try_call("ping") is None:
            self.log_info("子会话代理未连接，跳过关闭游戏。")
            self.info_set("状态", "子会话未连接")
            return True

        info = client.try_call("window_info") or {}
        if not info.get("exists"):
            self.log_info("子会话中《星布谷地》已关闭。")
            self.info_set("状态", "已关闭")
            return True

        self.log_info("正在向子会话内的《星布谷地》发送关闭请求……")
        client.try_call("close_windows", cls=GAME_HWND_CLASS, title_contains="PetitPlanet")
        for _ in self.loop(time_out=graceful_wait, yield_frame=False, raise_if_time_out=False, interval=0.3):
            cur = client.try_call("window_info") or {}
            if not cur.get("exists"):
                self.log_info("已关闭子会话内的《星布谷地》。")
                self.info_set("状态", "已关闭")
                return True
        self.log_info("已向子会话发送关闭请求，请确认游戏是否退出。")
        self.info_set("状态", "已发送关闭")
        return True

    def run(self) -> bool:
        force_kill = self.config.get("关闭方式") != CLOSE_MODE_GRACEFUL
        graceful_wait = max(1.0, min(20.0, float(self.config.get("等待正常退出(秒)") or 6.0)))

        if os.name != "nt":
            self.log_info("关闭游戏仅支持 Windows 端。")
            return False

        dm = self._device_manager()
        if dm is not None and callable(getattr(dm, "uses_child_session", None)) and dm.uses_child_session():
            return self._close_child_session_game(dm, graceful_wait=graceful_wait)

        hwnd_adapter = self._hwnd_adapter()
        hwnd = int(getattr(hwnd_adapter, "hwnd", 0) or 0)
        if not hwnd:
            self.log_info("未找到已连接的《星布谷地》窗口，跳过关闭。")
            self.info_set("状态", "未运行")
            return True

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.PostMessageW.restype = wintypes.BOOL
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        if not user32.IsWindow(hwnd):
            self.log_info("《星布谷地》窗口已关闭。")
            self.info_set("状态", "已关闭")
            return True

        cls_buf = ctypes.create_unicode_buffer(257)
        user32.GetClassNameW(hwnd, cls_buf, len(cls_buf))
        title_len = user32.GetWindowTextLengthW(hwnd)
        title_buf = ctypes.create_unicode_buffer(max(1, title_len + 1))
        if title_len > 0:
            user32.GetWindowTextW(hwnd, title_buf, len(title_buf))

        if cls_buf.value not in ALLOWED_CLASSES or not TITLE_PATTERN.fullmatch(title_buf.value):
            self.log_info("当前连接窗口不是《星布谷地》，为安全起见未执行关闭。")
            self.info_set("状态", "安全跳过")
            return False

        pid_val = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
        pid = int(pid_val.value)

        self.log_info("正在关闭《星布谷地》游戏窗口……")
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)

        for _ in self.loop(time_out=graceful_wait, yield_frame=False, raise_if_time_out=False, interval=0.25):
            if not user32.IsWindow(hwnd) and (pid <= 0 or not _is_process_alive(kernel32, pid)):
                self.log_info("已正常关闭《星布谷地》。")
                self.info_set("状态", "已正常关闭")
                return True

        if force_kill and pid > 0 and _is_process_alive(kernel32, pid):
            self.log_info("窗口未在预期时间内退出，正在强制结束《星布谷地》进程……")
            if _terminate_process(kernel32, pid):
                self.log_info("已关闭《星布谷地》。")
                self.info_set("状态", "已强制关闭")
                return True
            self.log_info("未能结束《星布谷地》进程，请检查权限后手动关闭。")
            self.info_set("状态", "强退失败")
            return False

        if not user32.IsWindow(hwnd):
            self.log_info("已关闭《星布谷地》窗口。")
            self.info_set("状态", "已关闭")
            return True

        self.log_info("已发送关闭请求，但游戏尚未退出。")
        self.info_set("状态", "未退出")
        return True
