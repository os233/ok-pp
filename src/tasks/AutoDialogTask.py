import re

from qfluentwidgets import FluentIcon

from ok import TriggerTask

from src.tasks.BasePPTask import BasePPTask

SKIP_PATTERN = re.compile(r"^跳过$")


class AutoDialogTask(BasePPTask, TriggerTask):
    """自动对话：剧情里出现「跳过」就点掉。

    识别区域按 1920×1080 的亚服中文界面估的，还没在实机上校准，所以默认关闭。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "自动对话"
        self.description = "剧情对话出现「跳过」时自动点击（未校准）"
        self.icon = FluentIcon.CHAT
        self.trigger_interval = 0.5
        self.default_config.update({"_enabled": False})

    def run(self):
        skip = self.ocr(
            box=self.box_of_screen(0.80, 0.0, 1.0, 0.12, name="dialog_skip"),
            match=SKIP_PATTERN,
            log=False,
        )
        if skip:
            self.click_box(skip[0], after_sleep=0.5)
            return True
        return False
