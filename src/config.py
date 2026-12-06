"""ok-pp 的 ok-script 声明式全局配置。

集中管理游戏目标、启动方式（Google Play / 官方启动器 / 直接启动）、三模式后台运行、
自动路径发现、模板 Split 流水线、OCR 与任务注册；``main.py`` / ``start_mcp.py`` 共用此配置。
"""

import os

from ok import ConfigOption

from src.core.game_locator import DEFAULT_GOOGLE_PLAY_URI, calculate_pc_exe_path
from src.interaction import PPInteraction

# 版本号由发布打包流程改写，本地开发保持 dev
version = "dev"

GAME_EXE = "PetitPlanet.exe"
GAME_HWND_CLASS = "UnityWndClass"
REPO_URL = "https://github.com/os233/ok-pp"

game_key_option = ConfigOption(
    "游戏按键",
    {
        # 原有键名保持稳定以兼容历史用户配置
        "交互": "f",
        "翻越": "space",
        "背包": "e",
        "地图": "m",
        "络米足迹": "l",
        "活动中心": "f2",
        "便携餐食": "z",
        "快速收起工具": "r",
        "工具环": "tab",
        "手机": "esc",
        # 补充《星布谷地》官方固定 PC 快捷键
        "星湾": "x",
        "相机": "c",
        "备忘录": "j",
        "表情动作": "q",
        "生活指南": "g",
        "星海唤舟": "f3",
        "显示鼠标": "alt",
        "慢走": "lctrl",
    },
    description="和游戏「设置 → 控制」保持一致，改过键位的话这里也要改",
)

launch_option = ConfigOption(
    "启动方式",
    {
        "启动模式": "自动识别",
        "Google Play 协议": DEFAULT_GOOGLE_PLAY_URI,
        "等待启动超时(秒)": 180,
    },
    description="控制启动游戏时是否经 Google Play Games 与星布谷地官方启动器拉起客户端",
    config_description={
        "启动模式": "自动识别会只读检测游戏渠道：Google Play 渠道走协议唤起启动器，否则优先官方启动器",
        "Google Play 协议": "Google Play Games on PC 启动协议地址（通常无需修改）",
        "等待启动超时(秒)": "等待启动器就绪与游戏窗口出现的超时上限（更新期间自动顺延）",
    },
    config_type={
        "启动模式": {
            "type": "drop_down",
            "options": ["自动识别", "Google Play 启动器", "官方启动器", "直接启动客户端"],
        },
    },
)

config = {
    "debug": False,
    "use_gui": True,
    "gui": {
        "type": "qt",
    },
    "custom_tasks": True,
    "config_folder": "configs",
    "screenshots_folder": "screenshots",
    "gui_title": "ok-pp",
    "game_name": "Petit Planet",
    "gui_icon": "icons/icon.png",
    "log_file": "logs/ok-pp.log",
    "error_log_file": "logs/ok-pp_error.log",
    "version": version,
    "global_configs": [game_key_option, launch_option],
    "my_app": ["src.globals", "Globals"],
    "start_timeout": 180,
    "wait_until_settle_time": 0.2,
    "ocr": {
        "lib": "onnxocr",
        "auto_simplify": True,
        "params": {"use_openvino": True},
    },
    "windows": {
        "exe": [GAME_EXE],
        "hwnd_class": GAME_HWND_CLASS,
        "calculate_pc_exe_path": calculate_pc_exe_path,
        # 关闭 StartController 直起 PetitPlanet.exe，交由 LauncherTask 按渠道通过启动器合法拉起
        "start_exe": False,
        # 非 ChildSession 走 PPInteraction 无感后台；ChildSession 内自动切 Pynput 置顶
        "interaction": [PPInteraction, "Pynput", "PyDirect"],
        # WGC 后台被遮挡可稳定截满 16:9 画面，失败时回退 BitBlt_RenderFull
        "capture_method": ["WGC", "BitBlt_RenderFull"],
        "check_hdr": False,
        "force_no_hdr": False,
        "require_bg": True,
    },
    # 启用 ok-script 原生 Windows ChildSession 隔离后台运行（Pro/Enterprise/Education 可选）
    "child_session": {
        "resolution": (1920, 1080),
        "nick": "《星布谷地》(Child Session)",
    },
    "window_size": {
        "width": 1200,
        "height": 800,
        "min_width": 600,
        "min_height": 450,
    },
    "supported_resolution": {
        "ratio": "16:9",
        "min_size": (1280, 720),
        "resize_to": [(2560, 1440), (1920, 1080), (1600, 900), (1280, 720)],
    },
    "template_matching": {
        # 优先采用 ok-script 3.x Split 拆分模板目录，并向下兼容已有 COCO 元数据
        "template_folder": os.path.join("assets", "templates"),
        "coco_feature_json": os.path.join("assets", "coco_annotations.json"),
        "default_horizontal_variance": 0.002,
        "default_vertical_variance": 0.002,
        "default_threshold": 0.8,
    },
    "links": {
        "default": {
            "github": REPO_URL,
            "faq": f"{REPO_URL}#readme",
        }
    },
    "about": (
        "<p style='color:red;'><strong>本软件免费开源，仅供个人学习与自动化研究使用，禁止商用。</strong></p>"
        "<p>仅通过画面识别与标准键鼠消息交互，不读内存、不改游戏文件、不注入进程。</p>"
    ),
    "onetime_tasks": [
        ["src.tasks.LauncherTask", "LauncherTask"],
        ["src.tasks.DailyTask", "DailyTask"],
        ["ok", "DiagnosisTask"],
    ],
    "trigger_tasks": [
        ["src.tasks.AutoDialogTask", "AutoDialogTask"],
    ],
}
