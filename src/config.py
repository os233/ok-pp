"""ok-pp 的 ok-script 配置。

所有任务、截图方式、OCR、分辨率都在这里登记，``main.py`` 直接把 ``config`` 交给 ``ok.OK``。
"""

import os

from ok import ConfigOption

# 版本号由打包流程改写，本地开发保持 dev
version = "dev"

GAME_EXE = "petitplanet.exe"
REPO_URL = "https://github.com/os233/ok-pp"

game_key_option = ConfigOption(
    "游戏按键",
    {
        "交互": "f",
        "跳跃": "space",
        "地图": "m",
        "背包": "b",
    },
    description="和游戏内按键设置保持一致，改过键位的话这里也要改",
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
        # PostMessage 能后台就后台，不行再退到前台输入
        "interaction": ["PostMessage", "Genshin", "Pynput", "PyDirect", "ForegroundPostMessage"],
        "capture_method": ["WGC", "BitBlt_RenderFull", "BitBlt"],
        "check_hdr": True,
        "force_no_hdr": False,
        "require_bg": False,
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
