"""《星布谷地》星空街市绕桥自动钓鱼任务（拱桥三维位姿定位 + H 形四点位循环 + 抢鱼回避）。"""

from __future__ import annotations

from typing import Any

from qfluentwidgets import FluentIcon

from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock
from src.tasks._bazaar_bridge_engine import BazaarBridgeFishingEngine
from src.tasks.BasePPTask import BasePPTask

GROUP_FISHING = "自动钓鱼"

BAZAAR_TARGET_OPTIONS: dict[str, int] = {
    "无限循环（直至手动停止、背包满或体力耗尽）": 0,
    "钓满 20 条鱼后停止": 20,
    "钓满 50 条鱼后停止": 50,
    "钓满 100 条鱼后停止": 100,
}


class BazaarBridgeFishingTask(BasePPTask):
    """星空街市绕桥自动钓鱼任务：拱桥图集定位、H 形四桥角自动往返钓鱼与他人在钓抢鱼回避。"""

    requires_foreground_input = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "星空街市绕桥自动钓鱼"
        self.description = "在星空街市河岸石桥四桥角循环自动钓鱼，支持抢鱼回避、零饥饿吃食物与渔获日报统计"
        self.group_name = GROUP_FISHING
        self.group_icon = FluentIcon.SEND
        self.icon = FluentIcon.SYNC
        self.default_config.update(
            {
                "计划钓获条数": "无限循环（直至手动停止、背包满或体力耗尽）",
                "抢鱼回避（有人在钓时自动避让）": True,
                "零饥饿自动吃食物": True,
                "统计钓获鱼类名称": True,
            }
        )
        self.config_description.update(
            {
                "计划钓获条数": "达到目标条数后自动收工；默认无限循环直至背包满、体力耗尽或手动停止",
                "抢鱼回避（有人在钓时自动避让）": "检测到其他玩家的浮漂/鱼线落点时自动避让或切换下一桥角",
                "零饥饿自动吃食物": "饥饿值为 0 或体力不足时自动按 Z 吃快捷栏食物",
                "统计钓获鱼类名称": "记录每次钓获的鱼种、品质与焕彩并同步至渔获日报",
            }
        )
        self.config_type["计划钓获条数"] = {"type": "drop_down", "options": list(BAZAAR_TARGET_OPTIONS.keys())}

    def run(self) -> bool:
        params = {
            "max_catches": BAZAAR_TARGET_OPTIONS.get(str(self.config.get("计划钓获条数") or ""), 0),
            "avoid_competition": bool(self.config.get("抢鱼回避（有人在钓时自动避让）", True)),
            "auto_eat": bool(self.config.get("零饥饿自动吃食物", True)),
            "record_harvest": bool(self.config.get("统计钓获鱼类名称", True)),
        }
        with bind_task_clock(self):
            runtime = PPRuntime(self, allow_background=True)
            try:
                frame = runtime.capture(stop_on_bad_frame=False)
                if int(frame.max()) == 0:
                    runtime.log("未获取到有效游戏画面，星空街市绕桥自动钓鱼安全停止。")
                    return False
                self.info_set("抢鱼回避", "开启" if params["avoid_competition"] else "关闭")
                ok = BazaarBridgeFishingEngine().execute(runtime, params)
                self.info_set("状态", "已完成" if ok else "已停止")
                return ok
            finally:
                runtime.release()
