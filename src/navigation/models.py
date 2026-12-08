"""导航异常类型定义。"""

from __future__ import annotations


class NavigationError(ValueError):
    """通用寻路与导航异常。"""


class GameWindowClosed(NavigationError):
    """目标游戏窗口已关闭。"""


class NavigationStuckError(NavigationError):
    """移动持续受阻超时。"""
