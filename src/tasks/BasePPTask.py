from ok import BaseTask

from src.config import game_key_option


class BasePPTask(BaseTask):
    """ok-pp 所有任务的基类，放跨任务共用的小工具。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def game_key(self, name: str) -> str:
        """按中文名取游戏按键，例如 ``self.game_key("交互")``。"""
        keys = self.get_global_config(game_key_option)
        return keys.get(name) or game_key_option.default_config[name]

    def press(self, name: str, after_sleep: float = 0.2):
        """按一次游戏内按键。"""
        self.send_key(self.game_key(name), after_sleep=after_sleep)
