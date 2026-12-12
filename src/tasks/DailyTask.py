"""一键日常编排任务：串联飞件箱、活动签到、络米足迹、万象收藏、星空街市交游与兑换码。"""

from __future__ import annotations

from typing import Any

from qfluentwidgets import FluentIcon

from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock
from src.tasks.BasePPTask import BasePPTask
from src.tasks.ClaimTasks import (
    GROUP_DAILY,
    _return_to_main_hud,
    parse_redeem_codes,
    run_claim_bazaar_daily,
    run_claim_encyclopedia,
    run_claim_events,
    run_claim_footprints,
    run_claim_mail,
    run_redeem_codes,
)

# 步骤名 -> 方法名（执行顺序）
DAILY_STEPS: dict[str, str] = {
    "飞件箱": "claim_mail",
    "活动签到": "claim_events",
    "络米足迹": "claim_loomi_footprints",
    "万象收藏": "claim_collection",
    "星空街市交游": "claim_bazaar_social",
}


class DailyTask(BasePPTask):
    """一键日常：按勾选顺序逐项领取，每项独立，单项跳过不影响后续步骤。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "一键日常"
        self.description = "飞件箱、活动签到、络米足迹、万象收藏、星空街市交游与兑换码一站式领取"
        self.group_name = GROUP_DAILY
        self.group_icon = FluentIcon.CALENDAR
        self.icon = FluentIcon.CALENDAR
        self.default_config.update({name: True for name in DAILY_STEPS})
        self.default_config["领完后删除已读飞件"] = False
        self.default_config["使用内置公测兑换码"] = False
        self.default_config["兑换码"] = ""
        self.default_config["强制重试已兑换码"] = False
        self.config_description.update(
            {
                "领完后删除已读飞件": "领取飞件箱附件后自动清理已读飞件（默认关闭）",
                "使用内置公测兑换码": "自动尝试内置公测兑换码（已兑换记录会自动跳过）",
                "兑换码": "自定义补充兑换码，每行一个或逗号分隔，留空跳过",
                "强制重试已兑换码": "忽略本地已兑换记录重新提交填入的码（默认关闭，开启后每次运行都会重试）",
            }
        )
        self.config_type["兑换码"] = {"type": "text_edit"}
        self._runtime: PPRuntime | None = None

    def _get_runtime(self) -> PPRuntime:
        if self._runtime is None:
            self._runtime = PPRuntime(self, allow_background=True)
        return self._runtime

    def run(self) -> None:
        done: list[str] = []
        skipped: list[str] = []
        with bind_task_clock(self):
            self._runtime = PPRuntime(self, allow_background=True)
            try:
                for step, method in DAILY_STEPS.items():
                    if self._runtime.stopped:
                        break
                    if not self.config.get(step):
                        continue
                    self.info_set("当前步骤", step)
                    ok = bool(getattr(self, method)())
                    (done if ok else skipped).append(step)

                use_builtin = bool(self.config.get("使用内置公测兑换码", False))
                if not self._runtime.stopped and (use_builtin or self.redeem_codes()):
                    self.info_set("当前步骤", "兑换码")
                    (done if self.redeem() else skipped).append("兑换码")

                if not self._runtime.stopped and (done or use_builtin or self.redeem_codes()):
                    returned = _return_to_main_hud(self._runtime)
                    self.info_set("返回大世界", "已确认" if returned else "未确认")
                self.info_set("完成", "、".join(done) or "无")
                self.info_set("跳过", "、".join(skipped) or "无")
                self.log_info(f"日常结束：完成 {len(done)} 项，跳过 {len(skipped)} 项", notify=True)
            finally:
                if self._runtime is not None:
                    self._runtime.release()
                    self._runtime = None

    def redeem_codes(self) -> list[str]:
        """把兑换码文本框拆成列表，去空行与重复项。"""
        raw = str(self.config.get("兑换码") or "")
        return parse_redeem_codes(raw)

    def claim_mail(self) -> bool:
        return run_claim_mail(
            self._get_runtime(),
            delete_read=self.config.get("领完后删除已读飞件") is True,
        )

    def claim_events(self) -> bool:
        return run_claim_events(self._get_runtime())

    def claim_loomi_footprints(self) -> bool:
        return run_claim_footprints(self._get_runtime())

    def claim_collection(self) -> bool:
        return run_claim_encyclopedia(self._get_runtime())

    def claim_bazaar_social(self) -> bool:
        return run_claim_bazaar_daily(self._get_runtime())

    def redeem(self) -> bool:
        return run_redeem_codes(
            self._get_runtime(),
            use_builtin=bool(self.config.get("使用内置公测兑换码", False)),
            custom_codes_raw=str(self.config.get("兑换码") or ""),
            force_retry=bool(self.config.get("强制重试已兑换码", False)),
        )
