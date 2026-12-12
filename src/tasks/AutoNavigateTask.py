"""《星布谷地》自动寻路任务：前往星空街市或按地图青色信标寻找指定友邻。"""

from __future__ import annotations

from typing import Any

from qfluentwidgets import FluentIcon

from src.navigation.beacon_nav import BeaconNavigator, start_map_tracking, travel_to_bazaar
from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock
from src.tasks.BasePPTask import BasePPTask

GROUP_LIFE = "生活与寻路"

NAV_MODE_BAZAAR = "前往星空街市（找艾莎莎尼传送）"
NAV_MODE_AISASHANI = "仅寻路找到艾莎莎尼"
NAV_MODE_CUSTOM = "寻路找指定友邻"


class AutoNavigateTask(BasePPTask):
    """3D 青色信标视觉伺服寻路任务（支持 ChildSession 与桌面后台）。"""

    # 连续 3D 行走与视角伺服依赖原始输入，普通桌面运行期间保持同一前台范围。
    requires_foreground_input = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "自动寻路"
        self.description = "利用地图「寻找友邻」青色信标 3D 视觉闭环寻路，支持自动前往星空街市或寻找任意友邻"
        self.group_name = GROUP_LIFE
        self.group_icon = FluentIcon.GLOBE
        self.icon = FluentIcon.SEND
        self.default_config.update(
            {
                "寻路目标": NAV_MODE_BAZAAR,
                "指定友邻名称": "艾莎莎尼",
                "寻路超时(秒)": 70,
            }
        )
        self.config_description.update(
            {
                "寻路目标": "选择自动前往星空街市、仅找艾莎莎尼，或按下方输入框寻找指定友邻",
                "指定友邻名称": "仅在「寻路找指定友邻」模式下生效，例如：艾莎莎尼、格连、云果、幻雪",
                "寻路超时(秒)": "单次寻路最长等待时间（秒）",
            }
        )
        self.config_type["寻路目标"] = {
            "type": "drop_down",
            "options": [NAV_MODE_BAZAAR, NAV_MODE_AISASHANI, NAV_MODE_CUSTOM],
        }
        self.config_type["指定友邻名称"] = {"type": "line_edit"}

    def run(self) -> bool:
        mode = str(self.config.get("寻路目标") or NAV_MODE_BAZAAR)
        custom_npc = str(self.config.get("指定友邻名称") or "").strip() or "艾莎莎尼"
        timeout_s = max(20.0, float(self.config.get("寻路超时(秒)") or 70))

        with bind_task_clock(self):
            runtime = PPRuntime(self, allow_background=True)
            try:
                if mode == NAV_MODE_BAZAAR:
                    self.info_set("目标", "星空街市")
                    ok = travel_to_bazaar(runtime, timeout_s=timeout_s)
                    self.info_set("结果", "已到达星空街市" if ok else "未到达")
                    return ok

                target_name = "艾莎莎尼" if mode == NAV_MODE_AISASHANI else custom_npc
                self.info_set("目标", target_name)
                runtime.log(f"开始自动寻路寻找友邻「{target_name}」……")
                if not start_map_tracking(runtime, target_name, category="友邻"):
                    self.info_set("结果", "地图追踪失败")
                    return False

                nav = BeaconNavigator(runtime)
                ok = nav.navigate_to(target_name, timeout_s=timeout_s)
                if ok:
                    runtime.log(f"【自动寻路】已到达「{target_name}」身边。")
                    self.info_set("结果", f"已到达 {target_name}")
                else:
                    runtime.log(f"【自动寻路】未能在限时内到达「{target_name}」，请检查周边地形。")
                    self.info_set("结果", "寻路超时")
                return ok
            finally:
                runtime.release()
