"""DailyTask 在 ok-script 测试环境里跑一遍，确认任务能实例化、配置项齐全、流程能走完。"""

import copy
import unittest

from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.tasks.DailyTask import DAILY_STEPS, DailyTask


class TestDailyTask(TaskTestCase):
    task_class = DailyTask
    # TaskTestCase 会改写 config，给它一份拷贝
    config = copy.deepcopy(config)

    def test_every_step_has_a_switch_and_a_method(self):
        for step, method in DAILY_STEPS.items():
            self.assertIs(True, self.task.default_config[step])
            self.assertTrue(callable(getattr(self.task, method)))

    def test_redeem_codes_strips_blanks_and_duplicates(self):
        self.task.config["兑换码"] = " ABC123 \n\nXYZ789\nABC123\n"
        try:
            self.assertEqual(["ABC123", "XYZ789"], self.task.redeem_codes())
        finally:
            self.task.config["兑换码"] = ""

    def test_game_key_reads_global_config(self):
        self.assertEqual("f", self.task.game_key("交互"))

    def test_run_skips_steps_without_templates(self):
        self.task.config.reset_to_default()
        self.task.run()
        self.assertEqual("无", self.task.info_get("完成"))
        self.assertEqual("、".join(DAILY_STEPS), self.task.info_get("跳过"))


if __name__ == "__main__":
    unittest.main()
