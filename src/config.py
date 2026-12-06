"""ok-pp 的 ok-script 配置。

所有任务、截图方式、交互层、OCR、分辨率都在这里登记，``main.py`` 直接把 ``config`` 交给 ``ok.OK``。
"""

import os

from ok import ConfigOption

from src.interaction import PPInteraction

# 版本号由打包流程改写，本地开发保持 dev
version = "dev"

GAME_EXE = "PetitPlanet.exe"
GAME_HWND_CLASS = "UnityWndClass"
REPO_URL = "https://github.com/os233/ok-pp"

game_key_option = ConfigOption(
    "游戏按键",
    {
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
    },
    description="和游戏「设置 → 控制」保持一致，改过键位的话这里也要改",
)

config = {
    "debug": False,
    "use_gui": True,
    "config_folder": "configs",
    "screenshots_folder": "screenshots",
    "gui_title": "ok-pp",
    "gui_icon": "icons/icon.png",
    "version": version,
    "global_configs": [game_key_option],
    "my_app": ["src.globals", "Globals"],
    "start_timeout": 120,
    "wait_until_settle_time": 0.2,
    "ocr": {
        "lib": "onnxocr",
        "auto_simplify": True,
        "params": {"use_openvino": True},
    },
    "windows": {
        "exe": [GAME_EXE],
        "hwnd_class": GAME_HWND_CLASS,
        # PPInteraction: 针对 Unity 2022.3 + MHYSDKInputSystem 定制（后台借光标 UI 交互 + 前台扫描码键盘）
        "interaction": [PPInteraction, "Pynput", "PyDirect"],
        # WGC 实测后台被遮挡可稳定 15ms/帧截满 1920x1080
        "capture_method": ["WGC", "BitBlt_RenderFull"],
        "check_hdr": False,
        "force_no_hdr": False,
        "require_bg": True,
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
        # 模板统一按 1920×1080 截图标注，debug 模式运行时 ok-script 会自动裁剪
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
    "onetime_tasks": [
        ["src.tasks.DailyTask", "DailyTask"],
        ["ok", "DiagnosisTask"],
    ],
    "trigger_tasks": [
        ["src.tasks.AutoDialogTask", "AutoDialogTask"],
    ],
}
