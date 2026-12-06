from typing import Any, Callable

from ok import BaseTask

from src.config import game_key_option


class BasePPTask(BaseTask):
    """ok-pp 所有任务的基类，封装游戏按键读取与交互层扩展能力。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def game_key(self, name: str) -> str:
        """按中文名取游戏按键，例如 ``self.game_key("交互")``。"""
        keys = self.get_global_config(game_key_option)
        return keys.get(name) or game_key_option.default_config[name]

    def press(
        self,
        name: str,
        *,
        down_time: float = 0.05,
        after_sleep: float = 0.2,
        restore_focus: bool = False,
    ) -> None:
        """按一次游戏内按键；使用 PPInteraction 时支持发完键自动切回原窗口。"""
        key = self.game_key(name)
        interaction = getattr(getattr(self, "executor", None), "interaction", None)
        if restore_focus and hasattr(interaction, "send_key"):
            interaction.send_key(key, down_time=down_time, restore_focus=True)
            if after_sleep > 0:
                self.sleep(after_sleep)
            return
        self.send_key(key, down_time=down_time, after_sleep=after_sleep)

    def operate(self, fun: Callable[[], Any], *, block: bool = True, restore_cursor: bool = True) -> Any:
        """在批量鼠标保护上下文中执行多步 UI 点击，只借用和还原一次光标。"""
        interaction = getattr(getattr(self, "executor", None), "interaction", None)
        if hasattr(interaction, "operate"):
            return interaction.operate(fun, block=block, restore_cursor=restore_cursor)
        return fun()

    def move_mouse_relative(self, dx: int, dy: int, *, steps: int = 5, delay: float = 0.005) -> bool:
        """发送相对鼠标位移以转动 3D 视角（需要游戏在前台）。"""
        interaction = getattr(getattr(self, "executor", None), "interaction", None)
        if hasattr(interaction, "move_mouse_relative"):
            return bool(interaction.move_mouse_relative(dx, dy, steps=steps, delay=delay))
        return False

    def ensure_foreground(self) -> bool:
        """将游戏窗口置前并等待 Unity 输入焦点就绪。"""
        interaction = getattr(getattr(self, "executor", None), "interaction", None)
        if hasattr(interaction, "ensure_foreground"):
            return bool(interaction.ensure_foreground())
        return False
