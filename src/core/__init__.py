"""ok-pp 核心基础设施模块。"""

from src.core.game_locator import (
    DEFAULT_GOOGLE_PLAY_PACKAGE,
    DEFAULT_GOOGLE_PLAY_URI,
    LAUNCHER_WINDOW_EXES,
    calculate_pc_exe_path,
    find_launcher_exe,
    get_google_play_launch_uri,
    is_google_play_channel,
    is_protocol_registered,
    normalize_launch_mode,
    read_game_channel_info,
    resolve_game_exe_from_path,
    resolve_launch_target,
)

__all__ = [
    "DEFAULT_GOOGLE_PLAY_PACKAGE",
    "DEFAULT_GOOGLE_PLAY_URI",
    "LAUNCHER_WINDOW_EXES",
    "calculate_pc_exe_path",
    "find_launcher_exe",
    "get_google_play_launch_uri",
    "is_google_play_channel",
    "is_protocol_registered",
    "normalize_launch_mode",
    "read_game_channel_info",
    "resolve_game_exe_from_path",
    "resolve_launch_target",
]
