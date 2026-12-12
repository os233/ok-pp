"""ok-pp 的 ok-script 声明式全局配置。

集中管理游戏目标、启动方式（Google Play / 官方启动器 / 直接启动）、三模式后台运行、
自动路径发现、模板 Split 流水线、OCR 与任务注册；``main.py`` / ``start_mcp.py`` 共用此配置。
"""

import os

from ok import ConfigOption
from ok.child_session import win_api

from src.core.game_locator import DEFAULT_GOOGLE_PLAY_URI, calculate_pc_exe_path
from src.interaction import PPInteraction

# 版本号由发布打包流程改写，本地开发保持 dev
version = "dev"

GAME_EXE = "PetitPlanet.exe"
GAME_HWND_CLASS = "UnityWndClass"
REPO_URL = "https://github.com/os233/ok-pp"


def _windows_interaction() -> list[type[PPInteraction] | str]:
    """仅向运行在 ChildSession 内的进程声明 Pynput，维持宿主的交互约束。"""
    in_child_session, _ = win_api.in_child_session()
    return ["Pynput"] if in_child_session else [PPInteraction]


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
        "前进": "w",
        "向左": "a",
        "后退": "s",
        "向右": "d",
        "冲刺": "lshift",
        "主动作": "left",
        "聊天": "enter",
    },
    description="和游戏「设置 → 控制」保持一致，改过键位的话这里也要改",
)

assist_filter_option = ConfigOption(
    "常驻辅助策略",
    {
        "自动对话推进键": "跟随交互键（默认 F）",
        "自动对话选项策略": "自动选第一项（推荐）",
        "避开友邻与功能菜单": True,
        "对话选项排除关键词": "",
        "常规拾取（[F] 拾取）": True,
        "成熟作物采摘（[F] 采摘）": False,
        "雪球拾取（[F] 拾取雪球）": False,
        "拾取补充白名单": "",
        "拾取排除黑名单": "",
    },
    description="控制常驻辅助中「自动对话」和「自动拾取」的推进键、选项保护与白/黑名单规则",
    config_description={
        "自动对话推进键": "自动对话翻页使用的按键；默认跟随游戏交互键（F），也可指定鼠标左键或空格",
        "自动对话选项策略": "遇到分支选项时的处理方式：自动选第一项、仅选唯一选项或直接暂停",
        "避开友邻与功能菜单": "开启后遇到送礼、换装、商店、传送、进食确认等菜单自动暂停等待手动操作",
        "对话选项排除关键词": "自定义对话选项黑名单（逗号/顿号/空格分隔），命中任意词即暂停自动点击",
        "常规拾取（[F] 拾取）": "自动拾取地面掉落物（不误点雪球或交谈）",
        "成熟作物采摘（[F] 采摘）": "靠近成熟作物出现「采摘」时自动按 F 采收",
        "雪球拾取（[F] 拾取雪球）": "雪地出现「拾取雪球」时自动拾取（默认关闭避免装满背包）",
        "拾取补充白名单": "需要额外自动按 F 交互的提示词（逗号/空格分隔，支持子串匹配）",
        "拾取排除黑名单": "绝不自动交互的提示词（优先级高于白名单）",
    },
    config_type={
        "自动对话推进键": {
            "type": "drop_down",
            "options": ["跟随交互键（默认 F）", "鼠标左键", "空格（Space）", "F"],
        },
        "自动对话选项策略": {
            "type": "drop_down",
            "options": ["自动选第一项（推荐）", "仅自动选唯一选项", "遇到选项暂停"],
        },
        "对话选项排除关键词": {"type": "line_edit"},
        "拾取补充白名单": {"type": "line_edit"},
        "拾取排除黑名单": {"type": "line_edit"},
    },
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
        "启动模式": "通过 Windows 安装记录识别渠道。Google Play 版优先使用注册协议，其他版本优先使用官方启动器。"
        "识别不准时可手动选择。",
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
    "global_configs": [game_key_option, launch_option, assist_filter_option],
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
        # 框架只在应用声明可用时选择 Pynput。宿主控 ChildSession 由框架配对远程代理。
        "interaction": _windows_interaction(),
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
    "task_category_colors": {
        "游戏启停": "#2E8558",
        "日常领奖": "#D4942A",
        "自动钓鱼": "#2A8C94",
        "生活与寻路": "#6D5BD0",
    },
    "custom_tabs": [
        ["src.gui.quick_assist_tab", "QuickAssistTab"],
        ["src.gui.fishing_report_tab", "FishingReportTab"],
    ],
    "onetime_tasks": [
        ["src.tasks.LauncherTask", "LauncherTask"],
        ["src.tasks.DailyTask", "DailyTask"],
        ["src.tasks.ClaimTasks", "ClaimMailTask"],
        ["src.tasks.ClaimTasks", "ClaimEventsTask"],
        ["src.tasks.ClaimTasks", "ClaimFootprintsTask"],
        ["src.tasks.ClaimTasks", "ClaimEncyclopediaTask"],
        ["src.tasks.ClaimTasks", "ClaimBazaarDailyTask"],
        ["src.tasks.ClaimTasks", "RedeemCodesTask"],
        ["src.tasks.FishingTask", "FishingTask"],
        ["src.tasks.CoastalFishingTask", "CoastalFishingTask"],
        ["src.tasks.BazaarBridgeFishingTask", "BazaarBridgeFishingTask"],
        ["src.tasks.AutoCookTask", "AutoCookTask"],
        ["src.tasks.AutoNavigateTask", "AutoNavigateTask"],
        ["src.tasks.CloseGameTask", "CloseGameTask"],
        ["ok", "DiagnosisTask"],
        ["src.tasks.LauncherTask", "EnterGameTask"],
    ],
    "trigger_tasks": [
        ["src.tasks.ResidentAssistTask", "ResidentAssistTask"],
        ["src.tasks.AutoDialogTask", "AutoDialogTask"],
    ],
}
