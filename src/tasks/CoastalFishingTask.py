"""《星布谷地》海岸巡逻自动钓鱼任务（三模式后台兼容 + 2D 等高线循岸 + ONNX 鱼影与码头避障）。"""

from __future__ import annotations

from typing import Any

from qfluentwidgets import FluentIcon

from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock
from src.tasks._coastal_fishing_engine import CoastalFishingEngine
from src.tasks.BasePPTask import BasePPTask

GROUP_FISHING = "自动钓鱼"

COASTAL_TARGET_OPTIONS: dict[str, int] = {
    "无限巡逻（直至手动停止、背包满或体力耗尽）": 0,
    "钓满 20 条鱼后停止": 20,
    "钓满 50 条鱼后停止": 50,
    "钓满 100 条鱼后停止": 100,
}

COASTAL_QUALITY_OPTIONS: dict[str, str] = {
    "全部鱼影（默认，见鱼就钓）": "all",
    "金边鱼影优先（无金边时钓普通鱼）": "gold_priority",
    "仅钓金边鱼影（跳过普通鱼）": "gold_only",
}

COASTAL_PROFILE_OPTIONS: dict[str, str] = {
    "2D 等高线智能控速（推荐）": "contour_2d",
    "2D 等高线纯步行": "contour_2d_walk",
}


class CoastalFishingTask(BasePPTask):
    """海岸巡逻自动钓鱼任务：最俯视循海岸线自动巡逻、ONNX 鱼影瞄准、木码头主动绕行与 M 地图偏航返海。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "海岸巡逻自动钓鱼"
        self.description = "沿海岸线自动巡逻识鱼抛竿，支持金边优先/仅金边、木码头绕行、S-curve 掉头与偏航大地图返海"
        self.group_name = GROUP_FISHING
        self.group_icon = FluentIcon.SEND
        self.icon = FluentIcon.GLOBE
        self.default_config.update(
            {
                "计划钓获条数": "无限巡逻（直至手动停止、背包满或体力耗尽）",
                "鱼影目标策略": "全部鱼影（默认，见鱼就钓）",
                "零饥饿自动吃食物": True,
                "统计钓获鱼类名称": True,
                "巡逻控速策略": "2D 等高线智能控速（推荐）",
                "起步未见海时自动大地图返海": False,
            }
        )
        self.config_description.update(
            {
                "计划钓获条数": "达到目标条数后自动收工；默认无限巡逻直至背包满、体力耗尽或手动停止",
                "鱼影目标策略": "支持见鱼即钓、金边优先或仅钓金边稀有鱼影",
                "零饥饿自动吃食物": "饥饿值为 0 或体力不足时自动按 Z 吃快捷栏食物",
                "统计钓获鱼类名称": "记录每次钓获的鱼种、品质与焕彩并同步至渔获日报",
                "巡逻控速策略": "默认 2D 距离场等高线追踪，弯道自动减速、直道自动奔跑",
                "起步未见海时自动大地图返海": "开启后在内陆通过 M 地图找回海岸；在星空街市会先离开返回本星",
            }
        )
        self.config_type["计划钓获条数"] = {"type": "drop_down", "options": list(COASTAL_TARGET_OPTIONS.keys())}
        self.config_type["鱼影目标策略"] = {"type": "drop_down", "options": list(COASTAL_QUALITY_OPTIONS.keys())}
        self.config_type["巡逻控速策略"] = {"type": "drop_down", "options": list(COASTAL_PROFILE_OPTIONS.keys())}

    def run(self) -> bool:
        params = {
            "max_catches": COASTAL_TARGET_OPTIONS.get(str(self.config.get("计划钓获条数") or ""), 0),
            "target_quality": COASTAL_QUALITY_OPTIONS.get(str(self.config.get("鱼影目标策略") or ""), "all"),
            "auto_eat": bool(self.config.get("零饥饿自动吃食物", True)),
            "record_harvest": bool(self.config.get("统计钓获鱼类名称", True)),
            "patrol_profile": COASTAL_PROFILE_OPTIONS.get(str(self.config.get("巡逻控速策略") or ""), "contour_2d"),
            "allow_start_map_return": bool(self.config.get("起步未见海时自动大地图返海", False)),
        }
        with bind_task_clock(self):
            runtime = PPRuntime(self, allow_background=True)
            try:
                frame = runtime.capture(stop_on_bad_frame=False)
                if int(frame.max()) == 0:
                    runtime.log("未获取到有效游戏画面，海岸巡逻自动钓鱼安全停止。")
                    return False
                self.info_set("策略", str(self.config.get("鱼影目标策略") or ""))
                engine = CoastalFishingEngine()
                ok = engine.execute(runtime, params)
                reason = getattr(engine, "last_stop_reason", "")
                if ok:
                    self.info_set("状态", "已完成")
                elif reason:
                    self.info_set("状态", f"已停止：{reason}")
                else:
                    self.info_set("状态", "已停止")
                return ok
            finally:
                runtime.release()
