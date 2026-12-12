"""《星布谷地》安全关闭游戏任务（三模式后台与 ChildSession 兼容）。"""

from __future__ import annotations

from typing import Any

from qfluentwidgets import FluentIcon

from src.config import GAME_HWND_CLASS
from src.interaction.game_window import GAME_TITLE, request_game_close, terminate_game
from src.tasks.BasePPTask import BasePPTask

GROUP_GAME_LIFECYCLE = "游戏启停"

_LEGACY_FORCE = "正常关闭，超时强退（推荐）"
CLOSE_MODE_FORCE = "正常关闭，超时强退"
CLOSE_MODE_GRACEFUL = "仅正常关闭"


class CloseGameTask(BasePPTask):
    """安全关闭当前已连接的《星布谷地》游戏窗口，支持超时强制结束与 ChildSession 转发。"""

    can_start_unbound = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "关闭游戏"
        self.description = "正常向《星布谷地》窗口发送关闭请求，可选超时后自动强退进程（常放在日常队列末尾）"
        self.group_name = GROUP_GAME_LIFECYCLE
        self.group_icon = FluentIcon.POWER_BUTTON
        self.icon = FluentIcon.POWER_BUTTON
        self.default_config.update(
            {
                "关闭方式": CLOSE_MODE_GRACEFUL,
                "等待正常退出(秒)": 6,
            }
        )
        self.config_description.update(
            {
                "关闭方式": "强退可能中断保存，仅对本会话已核验的进程生效。宿主控制子会话时只请求正常关闭。",
                "等待正常退出(秒)": "发送关闭信号后等待游戏自然退出的最长秒数（1~20）",
            }
        )
        self.config_type["关闭方式"] = {
            "type": "drop_down",
            "options": [CLOSE_MODE_GRACEFUL, CLOSE_MODE_FORCE],
        }

    def post_init(self) -> None:
        super().post_init()
        if self.config.get("关闭方式") == _LEGACY_FORCE:
            self.config["关闭方式"] = CLOSE_MODE_FORCE

    def _result(self, status: str, *, success: bool = False) -> bool:
        self.info_set("状态", status)
        self.log_info(f"关闭游戏 · {status}")
        return success

    def _close_child_session_game(self, dm: Any, *, graceful_wait: float) -> bool:
        client = dm.child_session_client()
        ping = client.try_call("ping")
        if not ping or not ping.get("ok"):
            return self._result("子会话未连接")
        info = client.try_call("window_info")
        if not info or "exists" not in info:
            return self._result("无法确认子会话窗口状态")
        if info["exists"] is False:
            return self._result("窗口已关闭", success=True)
        title = info.get("title") or ""
        if info["exists"] is not True or not GAME_TITLE.fullmatch(title):
            return self._result("子会话目标不匹配，已跳过")

        response = client.try_call("close_windows", cls=GAME_HWND_CLASS, title_contains=title)
        if not response or not response.get("closed"):
            return self._result("子会话未确认关闭请求")
        for _ in self.loop(time_out=graceful_wait, yield_frame=False, raise_if_time_out=False, interval=0.3):
            # 断连与窗口消失是两个不同状态，代理必须明确报告窗口已不存在。
            current = client.try_call("window_info")
            if current and current.get("exists") is False:
                return self._result("窗口已关闭", success=True)
        return self._result("未确认子会话窗口关闭")

    def _wait_for_exit(self, process: Any, seconds: float) -> bool:
        for _ in self.loop(time_out=seconds, yield_frame=False, raise_if_time_out=False, interval=0.25):
            if not process.is_running():
                return True
        return not process.is_running()

    def run(self) -> bool:
        graceful_wait = max(1.0, min(20.0, float(self.config.get("等待正常退出(秒)") or 6.0)))
        if self.runtime_mode == "child_session_host":
            return self._close_child_session_game(self._device_manager(), graceful_wait=graceful_wait)

        hwnd = getattr(self._hwnd_adapter(), "hwnd", 0)
        if not hwnd:
            return self._result("未绑定游戏窗口，已跳过")
        process = request_game_close(hwnd, GAME_HWND_CLASS)
        if process is None:
            return self._result("目标不匹配或无法发送关闭请求")
        if self._wait_for_exit(process, graceful_wait):
            return self._result("已正常关闭", success=True)
        if self.config.get("关闭方式") not in (CLOSE_MODE_FORCE, _LEGACY_FORCE):
            return self._result("正常关闭超时，游戏仍在运行")
        if terminate_game(process) and self._wait_for_exit(process, 3):
            return self._result("已强制关闭", success=True)
        return self._result("未确认进程退出")
