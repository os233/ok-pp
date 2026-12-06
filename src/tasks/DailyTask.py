from qfluentwidgets import FluentIcon

from src.tasks.BasePPTask import BasePPTask

# 步骤名 → 方法名。顺序就是执行顺序。
DAILY_STEPS = {
    "飞件箱": "claim_mail",
    "活动签到": "claim_events",
    "络米足迹": "claim_loomi_footprints",
    "万象收藏": "claim_collection",
    "星空街市交游": "claim_bazaar_social",
}


class DailyTask(BasePPTask):
    """一键日常：按勾选顺序逐项领取，每项独立，失败了不影响下一项。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "一键日常"
        self.description = "飞件箱、活动签到、络米足迹、万象收藏、星空街市交游"
        self.icon = FluentIcon.CALENDAR
        self.default_config.update({name: True for name in DAILY_STEPS})
        self.default_config["兑换码"] = ""
        self.config_description.update({
            "兑换码": "每行一个，留空跳过",
        })
        self.config_type["兑换码"] = {"type": "text_edit"}

    def run(self):
        done, skipped = [], []
        for step, method in DAILY_STEPS.items():
            if not self.config.get(step):
                continue
            self.info_set("当前步骤", step)
            ok = getattr(self, method)()
            (done if ok else skipped).append(step)
        if self.redeem_codes():
            self.redeem()
        self.info_set("完成", "、".join(done) or "无")
        self.info_set("跳过", "、".join(skipped) or "无")
        self.log_info(f"日常结束：完成 {len(done)} 项，跳过 {len(skipped)} 项", notify=True)

    def redeem_codes(self) -> list[str]:
        """把兑换码文本框拆成列表，去空行和重复。"""
        raw = self.config.get("兑换码") or ""
        return list(dict.fromkeys(line.strip() for line in raw.splitlines() if line.strip()))

    # 下面每一步都要等对应界面的模板采集好再实现，先统一返回 False 记作跳过

    def claim_mail(self) -> bool:
        return self._not_ready("飞件箱")

    def claim_events(self) -> bool:
        return self._not_ready("活动签到")

    def claim_loomi_footprints(self) -> bool:
        return self._not_ready("络米足迹")

    def claim_collection(self) -> bool:
        return self._not_ready("万象收藏")

    def claim_bazaar_social(self) -> bool:
        return self._not_ready("星空街市交游")

    def redeem(self) -> bool:
        return self._not_ready("兑换码")

    def _not_ready(self, step: str) -> bool:
        self.log_info(f"{step}：模板还没采集，先跳过")
        return False
