"""启动器全自动拉起与接管任务。

面向 Google Play Games on PC 与官方启动器分包渠道，替代直接启动 ``PetitPlanet.exe``：
1. 若游戏窗口已在运行，直接绑定捕获并同步 UI 连接状态；
2. 否则按全局「启动方式」配置自动识别渠道，通过 ``googleplaygames://`` 协议或官方启动器唤起 ``HYP.exe``；
3. 使用独立 ``PrintWindow`` 后台截取启动器画面并调用 OCR 识别右下角「开始游戏 / 更新 / 运行中」，
   直接向 CEF 渲染子窗口发送零抢焦后台点击（全程不劫持 ``DeviceManager``，杜绝启动器退出引发 ``Game Exited`` 误报）；
4. 待 ``PetitPlanet.exe`` 主窗口稳定后，通过标准设备刷新绑定游戏捕获并通知界面点亮已连接状态。
"""

from __future__ import annotations

import os
import re
from typing import Any

import psutil
import win32con
import win32gui
import win32process
from ok import TaskDisabledException, communicate, og
from ok.child_session.protocol import AgentError
from ok.util.process import execute
from qfluentwidgets import FluentIcon

from src.config import GAME_EXE, GAME_HWND_CLASS, launch_option
from src.core.game_locator import LAUNCHER_WINDOW_EXES, resolve_launch_target
from src.interaction.window import capture_window_client_bgr, click_window_bg, per_monitor_dpi
from src.tasks.BasePPTask import BasePPTask

# 启动器右下角主操作按钮识别规则（按运行中 -> 更新 -> 开始的优先级判定）
_RUNNING_RE = re.compile(r"(运行中|運行中|running)", re.IGNORECASE)
_UPDATE_RE = re.compile(r"(更新|update|下载|下載|download|获取游戏|獲取遊戲|get\s*game)", re.IGNORECASE)
_START_RE = re.compile(r"(开始游戏|開始遊戲|启动游戏|啟動遊戲|start\s*game|^start$|launch)", re.IGNORECASE)
_LAUNCHER_TITLE_RE = re.compile(r"(petit\s*planet|星布谷地|hoyoplay|米哈游启动器)", re.IGNORECASE)

_MIN_USABLE_WINDOW_SIZE = (640, 360)
_GAME_WINDOW_STABLE_SECONDS = 3.0
_START_CLICK_COOLDOWN_S = 10.0
_UPDATE_CLICK_COOLDOWN_S = 15.0
_UPDATE_MAX_EXTENSION_S = 900.0
_REFRESH_RETRY_INTERVAL_S = 2.0


def classify_launcher_button(text: str) -> str | None:
    """将启动器右下角 OCR 识别文本分类为 ``running`` / ``update`` / ``start`` 或 ``None``。"""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return None
    if _RUNNING_RE.search(cleaned):
        return "running"
    if _UPDATE_RE.search(cleaned):
        return "update"
    if _START_RE.search(cleaned):
        return "start"
    return None


def _get_client_size(hwnd: int) -> tuple[int, int]:
    try:
        with per_monitor_dpi():
            left, top, right, bottom = win32gui.GetClientRect(hwnd)
        return max(0, int(right - left)), max(0, int(bottom - top))
    except Exception:
        return 0, 0


def _find_matching_window(
    exe_names: tuple[str, ...] | list[str],
    *,
    hwnd_class: str | None = None,
    title_pattern: re.Pattern[str] | None = None,
    min_size: tuple[int, int] = _MIN_USABLE_WINDOW_SIZE,
    require_visible: bool = True,
) -> dict[str, Any] | None:
    """枚举满足进程名、类名/标题与最小客户区尺寸要求的顶层窗口。"""
    exe_set = {str(name).casefold() for name in exe_names if name}
    if not exe_set:
        return None

    pid_map: dict[int, str] = {}
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pname = proc.info.get("name") or ""
            if pname.casefold() in exe_set:
                pid_map[int(proc.info["pid"])] = pname
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not pid_map:
        return None

    candidates: list[tuple[bool, int, dict[str, Any]]] = []

    def _visit(hwnd: int, _lparam: int) -> bool:
        try:
            if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowEnabled(hwnd):
                return True
            visible = bool(win32gui.IsWindowVisible(hwnd))
            if require_visible and not visible:
                return True
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc_name = pid_map.get(int(pid))
            if not proc_name:
                return True
            cls_name = win32gui.GetClassName(hwnd) or ""
            if hwnd_class and cls_name != hwnd_class:
                return True
            title = win32gui.GetWindowText(hwnd) or ""
            if title_pattern and not title_pattern.search(title):
                return True
            iconic = bool(win32gui.IsIconic(hwnd))
            w, h = _get_client_size(hwnd)
            if not iconic and (w < min_size[0] or h < min_size[1]):
                return True
            candidates.append(
                (
                    not iconic,
                    w * h,
                    {
                        "hwnd": int(hwnd),
                        "pid": int(pid),
                        "process": proc_name,
                        "hwnd_class": cls_name,
                        "title": title,
                        "width": w,
                        "height": h,
                        "iconic": iconic,
                    },
                )
            )
        except Exception:
            pass
        return True

    win32gui.EnumWindows(_visit, 0)
    return max(candidates, key=lambda item: (item[0], item[1]))[2] if candidates else None


class LauncherTask(BasePPTask):
    """通过 Google Play / 官方启动器全自动拉起并接管《星布谷地》游戏窗口。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "启动游戏"
        self.description = "自动识别 Google Play 或官方启动器并启动《星布谷地》"
        self.icon = FluentIcon.PLAY
        # 设为前置自动启动任务：当 start_exe=False 时，启动任意业务任务前都会先自动执行本任务
        self.enable_after_start = True

    def post_init(self) -> None:
        super().post_init()
        self._install_preflight_guard()

    def _install_preflight_guard(self) -> None:
        """避免 Pynput/PyDirect 在游戏未启动前因 should_capture()=False 卡死在 TaskExecutor.next_frame。"""
        executor = getattr(self, "executor", None)
        if executor is None or getattr(executor, "_ok_pp_launcher_guard", False):
            return
        orig_next_frame = getattr(executor, "next_frame", None)
        can_capture = getattr(executor, "can_capture", None)
        if not callable(orig_next_frame) or not callable(can_capture):
            return

        def _guarded_next_frame(*args, **kwargs):
            if getattr(executor, "current_task", None) is self and not can_capture():
                return None
            return orig_next_frame(*args, **kwargs)

        executor.next_frame = _guarded_next_frame
        executor._ok_pp_launcher_guard = True

    # ==================== 窗口探测与等待辅助 ====================

    def _find_game_window(self) -> dict[str, Any] | None:
        return _find_matching_window([GAME_EXE], hwnd_class=GAME_HWND_CLASS)

    def _find_launcher_window(self) -> dict[str, Any] | None:
        return _find_matching_window(
            LAUNCHER_WINDOW_EXES,
            title_pattern=_LAUNCHER_TITLE_RE,
            require_visible=True,
        )

    def _launch_target_from_config(self) -> tuple[str, str | None, float]:
        cfg = self.get_global_config(launch_option) or {}
        mode = cfg.get("启动模式") or launch_option.default_config["启动模式"]
        custom_uri = cfg.get("Google Play 协议") or launch_option.default_config["Google Play 协议"]
        timeout = float(cfg.get("等待启动超时(秒)") or launch_option.default_config["等待启动超时(秒)"])
        resolved_mode, target = resolve_launch_target(mode, custom_uri=custom_uri)
        return resolved_mode, target, max(30.0, timeout)

    def _recover_oversized_window(self) -> None:
        """在 1080p 屏幕或子会话下自动适配超出屏幕边界的带边框游戏窗口，避免触发 pos_invalid 暂停。"""
        dm = self._device_manager()
        hwnd_win = getattr(dm, "hwnd_window", None)
        if hwnd_win is None or getattr(hwnd_win, "is_child_session", False):
            return
        hwnd = int(getattr(hwnd_win, "hwnd", 0) or 0)
        if not hwnd or getattr(hwnd_win, "pos_valid", True):
            return
        try:
            if win32gui.IsIconic(hwnd):
                return
        except Exception:
            return
        executor = getattr(self, "executor", None)
        resize_to = ((getattr(executor, "config", None) or {}).get("supported_resolution") or {}).get("resize_to")
        if not resize_to or not callable(getattr(hwnd_win, "try_resize_to", None)):
            return
        if hwnd_win.try_resize_to(resize_to):
            self.log_info(
                f"检测到游戏窗口超出屏幕边界，已自动适配为 {getattr(hwnd_win, 'width', 0)}x{getattr(hwnd_win, 'height', 0)}"
            )
            if getattr(executor, "paused", False) and callable(getattr(executor, "start", None)):
                executor.start()

    def _pause_aware_wait(self, seconds: float) -> None:
        """在游戏尚未绑定时执行暂停与取消感知的轻量等待。

        不经 ``TaskExecutor.sleep()``，避免 Pynput/PyDirect 在游戏窗口出现前因
        ``should_capture() == False`` 陷入阻塞。
        """
        remaining = max(0.0, float(seconds))
        if remaining <= 0:
            self._recover_oversized_window()
            return
        executor = getattr(self, "executor", None)
        check_enabled = getattr(executor, "check_enabled", None)
        exit_event = getattr(executor, "exit_event", None)
        deadline = self.active_time() + remaining
        while self.active_time() < deadline:
            self._recover_oversized_window()
            if callable(check_enabled):
                check_enabled()
            step = min(0.1, max(0.01, deadline - self.active_time()))
            if exit_event is not None and callable(getattr(exit_event, "wait", None)):
                if exit_event.wait(step):
                    return
            else:
                self.sleep(step)
                return
        self._recover_oversized_window()

    # ==================== 主执行流程 ====================

    def run(self) -> bool:
        dm = self._device_manager()
        # 模式 A（宿主控 ChildSession）：经子会话 Agent 全自动完成启动器/游戏拉起与接管
        if dm is not None and callable(getattr(dm, "uses_child_session", None)) and dm.uses_child_session():
            return self._run_child_session_host(dm)

        # 已运行快路径：游戏窗口已存在时直接绑定并刷新连接状态，不重新唤起启动器
        if self._find_game_window() is not None:
            self.log_info("检测到《星布谷地》已在运行，直接绑定游戏窗口")
            self._attach_game_capture(timeout=20.0, require_stable=False)
            return True

        resolved_mode, target, timeout = self._launch_target_from_config()
        if not target:
            raise TaskDisabledException("未能自动找到星布谷地客户端或启动器，请先手动打开一次游戏或配置启动方式")

        self.info_set("启动模式", resolved_mode)
        self.log_info(f"开始拉起游戏（模式={resolved_mode}）")
        if not execute(target):
            raise TaskDisabledException(f"无法执行启动目标（模式={resolved_mode}），请检查游戏与启动器安装状态")

        if resolved_mode == "direct":
            self._attach_game_capture(timeout=timeout, require_stable=True)
            return True

        # 启动器模式（google_play / launcher）：独立后台截帧识别并点击「开始游戏」
        launcher_win = self._wait_for_launcher_or_game(timeout=min(90.0, timeout))
        if launcher_win is not None:
            self._drive_launcher_to_start_game(launcher_win, timeout=timeout)

        self._attach_game_capture(timeout=timeout, require_stable=True)
        return True

    def _wait_for_launcher_or_game(self, *, timeout: float) -> dict[str, Any] | None:
        """等待星布谷地启动器窗口出现；若游戏窗口提前直接出现则返回 ``None``。"""
        self.info_set("当前阶段", "等待启动器窗口")
        for _ in self.loop(time_out=timeout, yield_frame=False, raise_if_time_out=False, interval=0.0):
            if self._find_game_window() is not None:
                return None
            launcher_win = self._find_launcher_window()
            if launcher_win is not None:
                if launcher_win.get("iconic"):
                    win32gui.ShowWindow(launcher_win["hwnd"], win32con.SW_RESTORE)
                    self._pause_aware_wait(0.5)
                    launcher_win = self._find_launcher_window() or launcher_win
                self.log_info(
                    f"发现启动器窗口: process={launcher_win['process']} "
                    f"class={launcher_win['hwnd_class']} size={launcher_win['width']}x{launcher_win['height']}"
                )
                return launcher_win
            self._pause_aware_wait(0.5)
        raise TaskDisabledException("等待星布谷地启动器窗口超时，请检查 Google Play Games 或启动器是否正常弹出")

    def _drive_launcher_to_start_game(self, launcher_win: dict[str, Any], *, timeout: float) -> None:
        """独立抓取启动器画面，通过 OCR 识别并后台点击「开始游戏 / 更新」。

        全程不改写 ``DeviceManager`` 捕获目标，避免启动器点击后自动关闭时被
        ``HwndWindow`` 监控误判为 ``Game Exited``。
        """
        self.info_set("当前阶段", "接管启动器并点击开始游戏")

        last_click_at = {"start": -float("inf"), "update": -float("inf")}
        start_at = self.active_time()
        deadline = start_at + timeout
        max_deadline = start_at + max(timeout, _UPDATE_MAX_EXTENSION_S)
        cur_launcher = launcher_win

        while self.active_time() < deadline:
            if self._find_game_window() is not None:
                self.log_info("检测到《星布谷地》游戏窗口已启动")
                return

            top_hwnd = int(cur_launcher.get("hwnd") or 0)
            frame = capture_window_client_bgr(top_hwnd) if top_hwnd else None
            if frame is None:
                refreshed = self._find_launcher_window()
                if refreshed is not None:
                    cur_launcher = refreshed
                self._pause_aware_wait(0.5)
                continue

            # 右下角主按钮区域（覆盖「开始游戏」「更新游戏」「运行中」等主动作胶囊按钮）
            ocr_boxes = (
                self.ocr(
                    x=0.65,
                    y=0.76,
                    to_x=0.96,
                    to_y=0.97,
                    frame=frame,
                    name="launcher_action_roi",
                    log=False,
                )
                or []
            )

            matched_action: tuple[str, Any] | None = None
            for box in ocr_boxes:
                action = classify_launcher_button(getattr(box, "name", ""))
                if action is not None:
                    matched_action = (action, box)
                    break

            now = self.active_time()
            if matched_action is None:
                self._pause_aware_wait(0.6)
                continue

            action, box = matched_action
            self.info_set("启动器按钮", action)
            if action == "running":
                self.log_info("启动器显示游戏运行中，等待游戏主窗口就绪")
                self._pause_aware_wait(1.0)
                continue

            if action == "update":
                # 更新期间动态顺延超时，避免下载资源时误报超时
                deadline = min(max_deadline, max(deadline, now + 60.0))
                if now - last_click_at["update"] >= _UPDATE_CLICK_COOLDOWN_S:
                    self.log_info(f"启动器需要更新，后台点击按钮: {getattr(box, 'name', '')}")
                    self._click_launcher_box(cur_launcher, box, frame_shape=frame.shape[:2])
                    last_click_at["update"] = now
                self._pause_aware_wait(1.0)
                continue

            if action == "start" and now - last_click_at["start"] >= _START_CLICK_COOLDOWN_S:
                self.log_info(f"识别到启动器按钮「{getattr(box, 'name', '')}」，执行后台点击")
                self._click_launcher_box(cur_launcher, box, frame_shape=frame.shape[:2])
                last_click_at["start"] = now
                self._pause_aware_wait(1.0)
                continue

            self._pause_aware_wait(0.6)

        raise TaskDisabledException("等待启动器拉起《星布谷地》超时，请检查启动器登录或更新提示")

    def _click_launcher_box(
        self,
        launcher_win: dict[str, Any],
        box: Any,
        *,
        frame_shape: tuple[int, int] | None = None,
    ) -> None:
        """将识别框中心映射回启动器客户区坐标，发送纯后台点击（自动路由 CEF 渲染子窗口）。"""
        top_hwnd = int(launcher_win.get("hwnd") or 0)
        if not top_hwnd:
            return
        cx, cy = self._box_center_in_client(top_hwnd, box, frame_shape=frame_shape)
        click_window_bg(top_hwnd, cx, cy)

    def _box_center_in_client(
        self,
        top_hwnd: int,
        box: Any,
        *,
        frame_shape: tuple[int, int] | None = None,
    ) -> tuple[int, int]:
        """将抓帧坐标系下的识别框中心换算到目标顶层窗口客户区物理像素坐标。"""
        if callable(getattr(box, "center", None)):
            bx, by = box.center()
        else:
            bx = float(getattr(box, "x", 0)) + float(getattr(box, "width", 0)) * 0.5
            by = float(getattr(box, "y", 0)) + float(getattr(box, "height", 0)) * 0.5
        cw, ch = _get_client_size(top_hwnd)
        fh, fw = frame_shape if frame_shape is not None else (0, 0)
        if cw > 0 and ch > 0 and fw > 0 and fh > 0 and (cw != fw or ch != fh):
            return round(bx * cw / fw), round(by * ch / fh)
        return round(bx), round(by)

    def _needs_capture_upgrade(self, dm: Any) -> bool:
        """检查游戏冷启动前是否曾因窗口不存在从 WGC 临时回退到 BitBlt，若是则需升回 WGC。"""
        preferred_cap = dm.get_preferred_capture() if callable(getattr(dm, "get_preferred_capture", None)) else None
        if preferred_cap != "WGC":
            return False
        cur_method = getattr(dm, "capture_method", None)
        return cur_method is not None and type(cur_method).__name__ != "WindowsGraphicsCaptureMethod"

    def _sync_connected_device_ui(self, dm: Any, game_win: dict[str, Any]) -> None:
        """将已就绪的游戏连接状态与分辨率同步回写到 DeviceManager 并通知 UI 顶栏刷新。"""
        preferred = dm.get_preferred_device() if callable(getattr(dm, "get_preferred_device", None)) else None
        hwnd_win = getattr(dm, "hwnd_window", None)
        width = int(getattr(hwnd_win, "width", 0) or game_win.get("width", 0))
        height = int(getattr(hwnd_win, "height", 0) or game_win.get("height", 0))
        if isinstance(preferred, dict):
            preferred["connected"] = True
            if width > 0 and height > 0:
                preferred["width"] = width
                preferred["height"] = height
                preferred["resolution"] = f"{width}x{height}"
        communicate.adb_devices.emit(True)

    def _attach_game_capture(self, *, timeout: float, require_stable: bool) -> None:
        """等待游戏主窗口稳定，通过标准设备刷新绑定 ``PetitPlanet.exe`` 并刷新 UI 连接状态。"""
        dm = self._device_manager()
        if dm is None:
            raise TaskDisabledException("DeviceManager 未就绪，无法绑定游戏窗口")

        self.info_set("当前阶段", "等待游戏主窗口就绪")
        self._recover_oversized_window()
        stable_size: tuple[int, int] | None = None
        stable_since: float | None = None
        game_win: dict[str, Any] | None = None
        for _ in self.loop(time_out=timeout, yield_frame=False, raise_if_time_out=False, interval=0.0):
            game_win = self._find_game_window()
            if game_win is None or game_win.get("iconic"):
                stable_size = None
                stable_since = None
                self._pause_aware_wait(0.3)
                continue
            cur_size = (game_win["width"], game_win["height"])
            if not require_stable:
                break
            now = self.active_time()
            if cur_size != stable_size:
                stable_size = cur_size
                stable_since = now
            elif stable_since is not None and now - stable_since >= _GAME_WINDOW_STABLE_SECONDS:
                break
            self._pause_aware_wait(0.3)
        else:
            raise TaskDisabledException("等待《星布谷地》游戏窗口就绪超时")

        # 游戏启动前若曾从 WGC 临时回退到 BitBlt，在窗口稳定后触发一次标准刷新升回 WGC
        if self._needs_capture_upgrade(dm):
            dm.do_refresh(True)
            self._pause_aware_wait(0.3)

        # 走标准单路径 do_refresh，避免与 RefreshAdb 线程并发互踩导致 device['connected'] 滞留 False
        last_refresh_at = -float("inf")
        for _ in self.loop(time_out=20.0, yield_frame=False, raise_if_time_out=False, interval=0.0):
            if self.executor.connected():
                break
            now = self.active_time()
            if now - last_refresh_at >= _REFRESH_RETRY_INTERVAL_S:
                dm.do_refresh(True)
                last_refresh_at = now
            self._pause_aware_wait(0.25)
        else:
            raise TaskDisabledException("绑定《星布谷地》游戏窗口捕获失败，请检查权限或窗口状态")

        if self.runtime_mode == "child_session_internal":
            hwnd_win = getattr(dm, "hwnd_window", None)
            if hwnd_win is not None and callable(getattr(hwnd_win, "bring_to_front", None)):
                hwnd_win.bring_to_front()

        start_controller = getattr(getattr(og, "app", None), "start_controller", None)
        if start_controller is not None:
            if hasattr(start_controller, "resize_to_requested_size"):
                start_controller.resize_to_requested_size()
            if hasattr(start_controller, "check_resolution"):
                err = start_controller.check_resolution()
                if err:
                    raise TaskDisabledException(f"游戏窗口分辨率不符合要求: {err}")

        assert game_win is not None
        self._sync_connected_device_ui(dm, game_win)
        self.info_set("当前阶段", "游戏已就绪")
        self.log_info("《星布谷地》游戏窗口已成功绑定并就绪")

    # ==================== 模式 A：宿主控 ChildSession 全自动接管 ====================

    @staticmethod
    def _agent_game_window_spec() -> dict[str, Any]:
        return {"exe": [GAME_EXE], "hwnd_class": GAME_HWND_CLASS, "title": None}

    @staticmethod
    def _agent_launcher_window_spec() -> dict[str, Any]:
        return {"exe": list(LAUNCHER_WINDOW_EXES), "hwnd_class": None, "title": "Petit Planet"}

    @staticmethod
    def _agent_has_game_window(client: Any) -> bool:
        try:
            windows = (client.call("top_windows") or {}).get("windows") or []
        except AgentError:
            return False
        for win in windows:
            if win.get("class") == GAME_HWND_CLASS and "petitplanet" in str(win.get("title") or "").casefold():
                return True
        return False

    def _run_child_session_host(self, dm: Any) -> bool:
        """在宿主控 ChildSession 模式下，经子会话 Agent 自动完成协议/启动器点击与游戏绑定。"""
        resolved_mode, target, timeout = self._launch_target_from_config()
        client = dm.child_session_client()
        if client.try_call("ping") is None:
            self.info_set("当前阶段", "连接子会话代理")
            communicate.child_session_connect.emit()
            exit_event = getattr(getattr(self, "executor", None), "exit_event", None)
            if not client.wait_until_reachable(timeout, exit_event):
                raise TaskDisabledException("子会话代理未就绪，请先在「子会话」页签点击启动并完成登录")

        game_spec = self._agent_game_window_spec()
        try:
            client.call("configure", window=game_spec)
            info = client.call("window_info")
        except AgentError as exc:
            raise TaskDisabledException(f"与子会话代理通信失败: {exc}") from exc

        if info.get("exists"):
            self.log_info("检测到子会话内《星布谷地》已在运行，直接绑定游戏窗口")
            self._attach_child_session_game(dm, client, timeout=20.0, require_stable=False)
            return True

        if not target:
            raise TaskDisabledException("未能自动找到星布谷地客户端或启动器，请先检查安装状态或配置启动方式")

        self.info_set("启动模式", resolved_mode)
        self.log_info(f"在子会话中拉起游戏（模式={resolved_mode}）")
        launch_kwargs: dict[str, Any] = {"path": target, "args": ""}
        if "://" not in target:
            launch_kwargs["cwd"] = os.path.dirname(target)
        try:
            client.call("launch", **launch_kwargs)
        except AgentError as exc:
            raise TaskDisabledException(f"子会话中执行启动目标失败: {exc}") from exc

        if resolved_mode in ("google_play", "launcher"):
            self._drive_child_session_launcher(client, timeout=timeout)

        self._attach_child_session_game(dm, client, timeout=timeout, require_stable=True)
        return True

    def _drive_child_session_launcher(self, client: Any, *, timeout: float) -> None:
        """在子会话中临时追踪启动器窗口，通过 OCR 与子会话内真实点击完成「开始游戏 / 更新」。"""
        game_spec = self._agent_game_window_spec()
        try:
            client.call("configure", window=self._agent_launcher_window_spec())
            self.info_set("当前阶段", "等待子会话启动器窗口")
            launcher_ready = False
            for _ in self.loop(time_out=min(90.0, timeout), yield_frame=False, raise_if_time_out=False, interval=0.0):
                if self._agent_has_game_window(client):
                    return
                info = client.try_call("window_info") or {}
                if info.get("exists") and int(info.get("width") or 0) >= _MIN_USABLE_WINDOW_SIZE[0]:
                    launcher_ready = True
                    self.log_info(
                        f"发现子会话启动器窗口: size={info.get('width')}x{info.get('height')}"
                    )
                    break
                self._pause_aware_wait(0.5)
            if not launcher_ready:
                raise TaskDisabledException("等待子会话启动器窗口超时，请检查 Google Play Games 或启动器状态")

            self.info_set("当前阶段", "接管子会话启动器并点击开始游戏")
            last_click_at = {"start": -float("inf"), "update": -float("inf")}
            clicked_start = False
            start_at = self.active_time()
            deadline = start_at + timeout
            max_deadline = start_at + max(timeout, _UPDATE_MAX_EXTENSION_S)

            while self.active_time() < deadline:
                if self._agent_has_game_window(client):
                    self.log_info("检测到子会话内《星布谷地》游戏窗口已启动")
                    return

                info = client.try_call("window_info") or {}
                if not info.get("exists"):
                    if clicked_start:
                        self.log_info("子会话启动器已收起，等待游戏主窗口出现")
                        return
                    self._pause_aware_wait(0.5)
                    continue

                try:
                    frame = client.frame()
                except AgentError:
                    frame = None
                if frame is None:
                    self._pause_aware_wait(0.5)
                    continue

                ocr_boxes = (
                    self.ocr(
                        x=0.65,
                        y=0.76,
                        to_x=0.96,
                        to_y=0.97,
                        frame=frame,
                        name="launcher_action_roi",
                        log=False,
                    )
                    or []
                )
                matched_action: tuple[str, Any] | None = None
                for box in ocr_boxes:
                    action = classify_launcher_button(getattr(box, "name", ""))
                    if action is not None:
                        matched_action = (action, box)
                        break

                now = self.active_time()
                if matched_action is None:
                    self._pause_aware_wait(0.6)
                    continue

                action, box = matched_action
                self.info_set("启动器按钮", action)
                if action == "running":
                    self._pause_aware_wait(1.0)
                    continue

                cw = int(info.get("width") or frame.shape[1])
                ch = int(info.get("height") or frame.shape[0])
                fh, fw = frame.shape[:2]
                bx, by = box.center() if callable(getattr(box, "center", None)) else (box.x + box.width * 0.5, box.y + box.height * 0.5)
                cx = round(bx * cw / fw) if fw > 0 else round(bx)
                cy = round(by * ch / fh) if fh > 0 else round(by)

                if action == "update":
                    deadline = min(max_deadline, max(deadline, now + 60.0))
                    if now - last_click_at["update"] >= _UPDATE_CLICK_COOLDOWN_S:
                        self.log_info(f"子会话启动器需要更新，点击按钮: {getattr(box, 'name', '')}")
                        client.try_call("front")
                        client.try_call("click", x=cx, y=cy, key="left", down_time=0.05)
                        last_click_at["update"] = now
                    self._pause_aware_wait(1.0)
                    continue

                if action == "start" and now - last_click_at["start"] >= _START_CLICK_COOLDOWN_S:
                    self.log_info(f"识别到子会话启动器按钮「{getattr(box, 'name', '')}」，执行点击 ({cx}, {cy})")
                    client.try_call("front")
                    client.try_call("click", x=cx, y=cy, key="left", down_time=0.05)
                    last_click_at["start"] = now
                    clicked_start = True
                    self._pause_aware_wait(1.0)
                    continue

                self._pause_aware_wait(0.6)

            raise TaskDisabledException("等待子会话启动器拉起《星布谷地》超时")
        finally:
            # 无论成功或失败，始终把子会话 Agent 恢复追踪游戏主窗口
            client.try_call("configure", window=game_spec)

    def _attach_child_session_game(self, dm: Any, client: Any, *, timeout: float, require_stable: bool) -> None:
        """等待子会话内游戏主窗口稳定，刷新宿主连接并确保游戏在子会话内置前。"""
        self.info_set("当前阶段", "等待子会话游戏主窗口就绪")
        stable_size: tuple[int, int] | None = None
        stable_since: float | None = None
        last_info: dict[str, Any] = {}
        for _ in self.loop(time_out=timeout, yield_frame=False, raise_if_time_out=False, interval=0.0):
            info = client.try_call("window_info") or {}
            w, h = int(info.get("width") or 0), int(info.get("height") or 0)
            if not info.get("exists") or w < _MIN_USABLE_WINDOW_SIZE[0] or h < _MIN_USABLE_WINDOW_SIZE[1]:
                stable_size = None
                stable_since = None
                self._pause_aware_wait(0.3)
                continue
            last_info = info
            if not require_stable:
                break
            now = self.active_time()
            if (w, h) != stable_size:
                stable_size = (w, h)
                stable_since = now
            elif stable_since is not None and now - stable_since >= _GAME_WINDOW_STABLE_SECONDS:
                break
            self._pause_aware_wait(0.3)
        else:
            raise TaskDisabledException("等待子会话内《星布谷地》游戏窗口就绪超时")

        last_refresh_at = -float("inf")
        for _ in self.loop(time_out=20.0, yield_frame=False, raise_if_time_out=False, interval=0.0):
            hwnd_win = getattr(dm, "hwnd_window", None)
            if hwnd_win is not None and callable(getattr(hwnd_win, "do_update_window_size", None)):
                hwnd_win.do_update_window_size()
            if self.executor.connected():
                break
            now = self.active_time()
            if now - last_refresh_at >= _REFRESH_RETRY_INTERVAL_S:
                dm.do_refresh(True)
                last_refresh_at = now
            self._pause_aware_wait(0.25)
        else:
            raise TaskDisabledException("绑定子会话《星布谷地》游戏捕获失败")

        client.try_call("front")
        if self.runtime_mode == "child_session_internal":
            hwnd_win = getattr(dm, "hwnd_window", None)
            if hwnd_win is not None and callable(getattr(hwnd_win, "bring_to_front", None)):
                hwnd_win.bring_to_front()

        start_controller = getattr(getattr(og, "app", None), "start_controller", None)
        if start_controller is not None and hasattr(start_controller, "check_resolution"):
            err = start_controller.check_resolution()
            if err:
                raise TaskDisabledException(f"子会话游戏窗口分辨率不符合要求: {err}")

        self._sync_connected_device_ui(
            dm,
            {"width": int(last_info.get("width") or 0), "height": int(last_info.get("height") or 0)},
        )
        self.info_set("当前阶段", "游戏已就绪")
        self.log_info("子会话内《星布谷地》游戏窗口已成功绑定并就绪")
