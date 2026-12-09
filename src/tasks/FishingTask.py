"""《星布谷地》定点自动钓鱼任务（三模式后台兼容 + 渔获台账持久化）。

完整流程：
1. 零饥饿自动吃食物与空挥熔断（防过饱弹窗拦截）；
2. 自动切出钓竿 + 可选抛竿落点自动瞄准鱼影（兼容淡水池塘、海岸及星空街市运河，支持金边优先）；
3. 多尺度黄色咬钩图标识别 + 初始提竿 + 细红线抗断脉冲控线；
4. 自动关闭新图鉴/渔获气泡并 OCR 识别鱼种/焕彩/品质，实时写入 06:00 日切渔获台账。
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from qfluentwidgets import FluentIcon

from src.core.fishing_stats import FishingSessionTracker
from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock, task_time
from src.tasks.BasePPTask import BasePPTask
from src.vision.bazaar_fishing_vision import (
    detect_bazaar_canal_fish,
    is_bazaar_canal_water,
    segment_bazaar_canal,
)
from src.vision.coastal_vision import (
    CoastalAdaptiveTracker,
    CoastalVision,
    aim_and_cast_reticle,
    detect_fish_shadows,
    detect_runtime_reticle,
    normalize_fish_target_quality,
)
from src.vision.dialogue_pickup_vision import DialogueDetector
from src.vision.fishing_vision import (
    BAG_FULL_KEYWORDS,
    CENTER_TOAST_ROI,
    MAX_EAT_ATTEMPTS,
    NO_STAMINA_KEYWORDS,
    REJECT_CAST_KEYWORDS,
    BiteHit,
    FishingVision,
    dismiss_fishing_blocking_popup,
    ensure_fishing_rod_equipped,
    format_harvest_summary,
    inspect_catch_toast_rarity,
    is_cast_line_active,
    make_idle_hud_ready_fn,
    make_pre_eat_ready_fn,
    recognize_catch_info,
    retract_cast_and_wait,
    retract_if_line_still_active,
    run_reel_loop,
)
from src.vision.fishing_vision import (
    set_left_hold as _set_left_hold,
)
from src.vision.food_vision import FoodVision, dismiss_overeat_confirm, perform_safe_eat

GROUP_FISHING = "自动钓鱼"

CAST_COUNT_OPTIONS: dict[str, int] = {
    "10 竿（快速测试）": 10,
    "20 竿（推荐）": 20,
    "50 竿": 50,
    "100 竿": 100,
}

CAST_HOLD_OPTIONS: dict[str, float] = {
    "近距离（蓄力 0.20 秒）": 0.20,
    "中距离（蓄力 0.35 秒，推荐）": 0.35,
    "远距离（蓄力 0.65 秒）": 0.65,
}

SPOT_QUALITY_OPTIONS: dict[str, str] = {
    "全部鱼影（默认，见鱼就钓）": "all",
    "金边鱼影优先（无金边时钓普通鱼）": "gold_priority",
}


class FishingTask(BasePPTask):
    """定点自动钓鱼任务（支持 ChildSession 与普通桌面后台）。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "定点自动钓鱼"
        self.description = "自动切竿、抛竿瞄准鱼影、识别咬钩图标、细红线脉冲防断线、零饥饿吃食物并记录渔获日报"
        self.group_name = GROUP_FISHING
        self.group_icon = FluentIcon.SEND
        self.icon = FluentIcon.FLAG
        self.default_config.update(
            {
                "计划抛竿次数": "20 竿（推荐）",
                "抛竿蓄力时长": "中距离（蓄力 0.35 秒，推荐）",
                "抛竿自动瞄准鱼影": True,
                "鱼影目标策略": "全部鱼影（默认，见鱼就钓）",
                "零饥饿自动吃食物": True,
                "统计钓获鱼类名称": True,
            }
        )
        self.config_description.update(
            {
                "计划抛竿次数": "本次定点钓鱼最多执行的抛竿轮次",
                "抛竿蓄力时长": "关闭自动瞄准或水域未检出鱼影回退直抛时的蓄力时长",
                "抛竿自动瞄准鱼影": "按住左键瞄准落点圈自动锁鱼，兼容淡水池塘、海边与星空街市运河",
                "鱼影目标策略": "选择优先锁定金边稀有鱼影还是见鱼即钓",
                "零饥饿自动吃食物": "饥饿为 0 或提示没有力气时自动按 Z 吃快捷栏食物",
                "统计钓获鱼类名称": "通过 OCR 记录每次钓获的鱼种、品质与焕彩并同步至渔获日报",
            }
        )
        self.config_type["计划抛竿次数"] = {"type": "drop_down", "options": list(CAST_COUNT_OPTIONS.keys())}
        self.config_type["抛竿蓄力时长"] = {"type": "drop_down", "options": list(CAST_HOLD_OPTIONS.keys())}
        self.config_type["鱼影目标策略"] = {"type": "drop_down", "options": list(SPOT_QUALITY_OPTIONS.keys())}

    @staticmethod
    def _record_catch_info(
        runtime: PPRuntime,
        counts: Counter[str],
        *,
        dialogue_frame: Any = None,
        toast_frames: tuple[Any, ...] = (),
        live_fallback: bool = True,
    ) -> Any:
        info = recognize_catch_info(
            runtime,
            dialogue_frame=dialogue_frame,
            toast_frames=toast_frames,
            live_fallback=live_fallback,
        )
        if info.name:
            counts[info.name] += 1
        return info

    @staticmethod
    def _is_zero_hunger(food_vision: FoodVision, frame: Any) -> bool:
        if not food_vision.ready:
            return False
        st = food_vision.inspect(frame)
        return st.hud_visible and st.hunger_zero

    @staticmethod
    def _try_fallback_eat(
        runtime: PPRuntime,
        food_vision: FoodVision,
        ref_frame: Any,
        *,
        auto_eat: bool,
        exhausted_recoveries: int,
        reason: str,
        fishing_vision: FishingVision | None = None,
        adapter: Any = None,
        dialogue_detector: Any = None,
    ) -> tuple[bool, bool, int]:
        if adapter is not None:
            adapter.release()
        if not auto_eat or exhausted_recoveries >= MAX_EAT_ATTEMPTS:
            runtime.log(f"{reason}，自动钓鱼安全停止。")
            return (False, False, exhausted_recoveries)
        st_now = food_vision.inspect(ref_frame) if (food_vision.ready and ref_frame is not None) else None
        if st_now is not None and st_now.hud_visible and not st_now.food_configured:
            runtime.log("检测到角色没有力气且快捷栏未配置食物，自动钓鱼安全停止。")
            return (False, False, exhausted_recoveries)
        ref_frame = retract_if_line_still_active(
            runtime, adapter, fishing_vision, ref_frame, retract_fn=retract_cast_and_wait
        )
        if runtime.stopped:
            return (False, False, exhausted_recoveries)
        next_recoveries = exhausted_recoveries + 1
        toast_chk = (
            (lambda f: runtime.find_text(NO_STAMINA_KEYWORDS, roi=CENTER_TOAST_ROI, frame=f) is not None)
            if callable(getattr(runtime, "find_text", None))
            else None
        )
        ate_ok, _, _ = perform_safe_eat(
            runtime,
            food_vision,
            ref_frame,
            max_attempts=1,
            stamina_toast_active_fn=toast_chk,
            idle_hud_ready_fn=make_idle_hud_ready_fn(fishing_vision),
            pre_eat_ready_fn=make_pre_eat_ready_fn(fishing_vision, dialogue_detector=dialogue_detector),
            pre_eat_settle_s=0.12 if adapter is not None else 0.0,
        )
        return (True, ate_ok, next_recoveries)

    def run(self) -> bool:
        max_casts = CAST_COUNT_OPTIONS.get(str(self.config.get("计划抛竿次数") or ""), 20)
        cast_hold = CAST_HOLD_OPTIONS.get(str(self.config.get("抛竿蓄力时长") or ""), 0.35)
        auto_aim = bool(self.config.get("抛竿自动瞄准鱼影", True))
        raw_quality = SPOT_QUALITY_OPTIONS.get(str(self.config.get("鱼影目标策略") or ""), "all")
        target_quality = "gold_priority" if normalize_fish_target_quality(raw_quality) != "all" else "all"
        auto_eat = bool(self.config.get("零饥饿自动吃食物", True))
        record_harvest = bool(self.config.get("统计钓获鱼类名称", True))
        bite_timeout = 18.0
        reel_timeout = 45.0

        with bind_task_clock(self):
            runtime = PPRuntime(self, allow_background=True)
            vision = FishingVision()
            coastal_vision = CoastalVision()
            adaptive_tracker = CoastalAdaptiveTracker()
            detector = DialogueDetector()
            food_vision = FoodVision()
            adapter = runtime._foreground_input()

            if not vision.bite_ready:
                runtime.log("缺少咬钩图标模板（assets/vision/fishing/bite_icon.png），无法启动自动钓鱼。")
                return False

            aim_enabled = auto_aim and coastal_vision.reticle_ready
            aim_suffix = "（优先金边）" if (aim_enabled and target_quality == "gold_priority") else ""
            aim_note = f" + 抛竿落点自动瞄准鱼影{aim_suffix}" if aim_enabled else ""
            eat_note = " + 零饥饿自动吃食物" if (auto_eat and food_vision.ready) else ""
            runtime.log(
                f"开始定点自动钓鱼（计划 {max_casts} 竿，抛竿蓄力 {cast_hold:.2f}s{aim_note}，咬钩图标 + 红线防断线{eat_note}）……"
            )

            casts = 0
            catches = 0
            gold_catches = 0
            eats = 0
            gold_casts = 0
            bite_timeouts = 0
            reel_failures = 0
            exhausted_recoveries = 0
            stop_reason = ""
            harvest_counts: Counter[str] = Counter()
            stats_tracker = FishingSessionTracker(
                "spot",
                record_harvest=record_harvest,
                meta={"auto_aim": aim_enabled, "target_quality": target_quality},
            )
            max_loop_guards = max_casts * 2 + 8
            loop_steps = 0

            try:
                while casts < max_casts and loop_steps < max_loop_guards:
                    loop_steps += 1
                    idx = casts + 1
                    self.info_set("抛竿", f"{casts}/{max_casts}")
                    self.info_set("钓获", catches)
                    if runtime.stopped:
                        stop_reason = "手动停止"
                        return False

                    pre_frame = runtime.capture(stop_on_bad_frame=False)
                    if int(pre_frame.max()) == 0:
                        stop_reason = "未获取到游戏画面"
                        runtime.log("未获取到有效游戏画面，定点自动钓鱼安全停止。")
                        return False

                    if runtime.find_text(BAG_FULL_KEYWORDS, roi=CENTER_TOAST_ROI, frame=pre_frame) is not None:
                        stop_reason = "背包已满或钓具异常"
                        runtime.log("检测到背包已满或钓具状态提示，自动钓鱼安全停止。")
                        break

                    d_hit = detector.detect(pre_frame)
                    if d_hit is not None:
                        if d_hit.kind == "choice" and dismiss_overeat_confirm(runtime, pre_frame):
                            pre_frame = runtime.capture()
                        else:
                            runtime.press_key("skip", post_delay=0.5)
                            pre_frame = runtime.capture()

                    if (
                        vision.tool_tab_ready
                        and not vision.is_tool_visible(pre_frame)
                        and not vision.is_fishing_rod_active(pre_frame)
                    ):
                        cleared, refreshed = dismiss_fishing_blocking_popup(runtime, pre_frame)
                        if cleared and refreshed is not None:
                            pre_frame = refreshed

                    if casts == 0 and vision.tool_tab_ready and vision.is_tool_visible(pre_frame):
                        if not ensure_fishing_rod_equipped(runtime, adapter, vision, frame=pre_frame):
                            stop_reason = "未手持钓竿"
                            return False
                        pre_frame = runtime.capture()

                    if food_vision.ready:
                        food_st = food_vision.inspect(pre_frame)
                        if food_st.hud_visible and food_st.hunger_zero:
                            if not auto_eat:
                                stop_reason = "饥饿值为 0"
                                runtime.log("检测到饥饿值为 0 且未开启自动吃食物，自动钓鱼安全停止。")
                                break
                            if not food_st.food_configured:
                                stop_reason = "未配置快捷食物"
                                runtime.log("检测到饥饿值为 0 但快捷栏未配置食物，自动钓鱼安全停止。")
                                break
                            if food_st.should_eat:
                                adapter.release()
                                ate_ok, eaten_now, after_eat = perform_safe_eat(
                                    runtime,
                                    food_vision,
                                    pre_frame,
                                    max_attempts=MAX_EAT_ATTEMPTS,
                                    idle_hud_ready_fn=make_idle_hud_ready_fn(vision),
                                    pre_eat_ready_fn=make_pre_eat_ready_fn(vision, dialogue_detector=detector),
                                    pre_eat_settle_s=0.12,
                                )
                                if after_eat is not None:
                                    pre_frame = after_eat
                                if ate_ok:
                                    if eaten_now > 0:
                                        eats += eaten_now
                                        runtime.log(f"检测到饥饿值为 0，已自动按 Z 吃食物（累计 {eats} 次）。", detail=True)
                                else:
                                    stop_reason = "食物已耗尽"
                                    runtime.log("连续 2 次按 Z 后饥饿值仍为 0，自动钓鱼安全停止。")
                                    break

                    cast_aim_res = None
                    already_cast = (
                        (vision.tool_tab_ready or vision.rod_action_ready)
                        and is_cast_line_active(vision, pre_frame)
                        and not vision.is_tool_visible(pre_frame, runtime, allow_ocr=True)
                    )
                    if already_cast:
                        if runtime.find_text(NO_STAMINA_KEYWORDS, roi=CENTER_TOAST_ROI, frame=pre_frame) is not None:
                            cont, ate_ok, exhausted_recoveries = self._try_fallback_eat(
                                runtime,
                                food_vision,
                                pre_frame,
                                auto_eat=auto_eat,
                                exhausted_recoveries=exhausted_recoveries,
                                reason="检测到角色没有力气无法使用鱼竿",
                                fishing_vision=vision,
                                adapter=adapter,
                                dialogue_detector=detector,
                            )
                            if not cont:
                                stop_reason = "体力不足"
                                break
                            if ate_ok:
                                eats += 1
                            continue
                        casts += 1
                    else:
                        if aim_enabled:
                            used_coastal_detector = False

                            def _detect_stationary_fish(frame: Any) -> list[Any]:
                                nonlocal used_coastal_detector
                                bazaar_water = segment_bazaar_canal(frame)
                                if is_bazaar_canal_water(frame, water_mask=bazaar_water):
                                    return detect_bazaar_canal_fish(frame, water_mask=bazaar_water)
                                used_coastal_detector = True
                                return detect_fish_shadows(frame, tracker=adaptive_tracker)

                            aim_res = aim_and_cast_reticle(
                                runtime,
                                adapter,
                                coastal_vision,
                                vision,
                                mode="stationary",
                                fallback_hold_s=cast_hold,
                                target_quality=target_quality,
                                fish_detector=_detect_stationary_fish,
                                tracker=adaptive_tracker,
                            )
                            if aim_res.status == "stopped" or runtime.stopped:
                                stop_reason = "手动停止"
                                return False
                            if used_coastal_detector and aim_res.status != "stamina":
                                adapt_note = adaptive_tracker.record_aim_outcome(aim_res, now=task_time.monotonic())
                                if adapt_note:
                                    runtime.log(adapt_note, detail=True)
                            if aim_res.status == "stamina":
                                cont, ate_ok, exhausted_recoveries = self._try_fallback_eat(
                                    runtime,
                                    food_vision,
                                    aim_res.frame,
                                    auto_eat=auto_eat,
                                    exhausted_recoveries=exhausted_recoveries,
                                    reason="检测到角色没有力气无法继续抛竿",
                                    fishing_vision=vision,
                                    adapter=adapter,
                                    dialogue_detector=detector,
                                )
                                if not cont:
                                    stop_reason = "体力不足"
                                    break
                                if ate_ok:
                                    eats += 1
                                continue
                            cast_aim_res = aim_res
                            if aim_res.target_is_gold:
                                gold_casts += 1
                        else:
                            adapter.check()
                            _set_left_hold(adapter, True, allow_background=True)
                            try:
                                adapter.wait(cast_hold, restore=False)
                            finally:
                                _set_left_hold(adapter, False, allow_background=True)

                        cast_confirm_deadline = task_time.monotonic() + 2.2
                        cast_confirmed = not vision.tool_tab_ready
                        exhausted_toast = False
                        check_frame = pre_frame
                        while task_time.monotonic() < cast_confirm_deadline and not runtime.stopped:
                            runtime.sleep(0.12)
                            check_frame = runtime.capture()
                            if vision.tool_tab_ready and not vision.is_tool_visible(check_frame):
                                if runtime.find_text(NO_STAMINA_KEYWORDS, roi=CENTER_TOAST_ROI, frame=check_frame) is not None:
                                    exhausted_toast = True
                                else:
                                    cast_confirmed = True
                                break

                        if runtime.stopped:
                            stop_reason = "手动停止"
                            return False

                        if not exhausted_toast and not cast_confirmed:
                            check_frame = runtime.capture()
                            if runtime.find_text(NO_STAMINA_KEYWORDS, roi=CENTER_TOAST_ROI, frame=check_frame) is not None:
                                exhausted_toast = True

                        if exhausted_toast:
                            cont, ate_ok, exhausted_recoveries = self._try_fallback_eat(
                                runtime,
                                food_vision,
                                check_frame,
                                auto_eat=auto_eat,
                                exhausted_recoveries=exhausted_recoveries,
                                reason="检测到角色没有力气无法继续抛竿",
                                fishing_vision=vision,
                                adapter=adapter,
                                dialogue_detector=detector,
                            )
                            if not cont:
                                stop_reason = "体力不足"
                                break
                            if ate_ok:
                                eats += 1
                            continue

                        if not cast_confirmed:
                            if runtime.find_text(REJECT_CAST_KEYWORDS, roi=CENTER_TOAST_ROI, frame=check_frame) is not None:
                                stop_reason = "离水面过远无法抛竿"
                                runtime.log("当前位置离水面太远或无法抛竿，请靠近水边面向水面后再试。")
                                break
                            casts += 1
                            runtime.sleep(0.6)
                            continue
                        casts += 1

                    bite_deadline = task_time.monotonic() + bite_timeout
                    bite_start = task_time.monotonic()
                    bite_hit: BiteHit | None = None
                    early_dialogue = False
                    cast_cancelled = False
                    cancelled_by_stamina = False
                    tab_return_streak = 0
                    frame = pre_frame

                    while task_time.monotonic() < bite_deadline and not runtime.stopped:
                        frame = runtime.capture()
                        hit = vision.detect_bite(frame)
                        if hit is not None:
                            bite_hit = hit
                            break
                        if detector.detect(frame) is not None:
                            early_dialogue = True
                            break
                        if vision.tool_tab_ready and (task_time.monotonic() - bite_start) >= 1.8:
                            if vision.is_tool_visible(frame):
                                tab_return_streak += 1
                                if tab_return_streak >= 3:
                                    cast_cancelled = True
                                    if (
                                        self._is_zero_hunger(food_vision, frame)
                                        or runtime.find_text(NO_STAMINA_KEYWORDS, roi=CENTER_TOAST_ROI, frame=frame) is not None
                                    ):
                                        cancelled_by_stamina = True
                                    break
                            else:
                                tab_return_streak = 0
                        runtime.sleep(0.06)

                    if runtime.stopped:
                        stop_reason = "手动停止"
                        return False

                    if cast_cancelled:
                        if cancelled_by_stamina:
                            casts = max(0, casts - 1)
                            cont, ate_ok, exhausted_recoveries = self._try_fallback_eat(
                                runtime,
                                food_vision,
                                frame,
                                auto_eat=auto_eat,
                                exhausted_recoveries=exhausted_recoveries,
                                reason="检测到角色没有力气无法抛竿",
                                fishing_vision=vision,
                                adapter=adapter,
                                dialogue_detector=detector,
                            )
                            if not cont:
                                stop_reason = "体力不足"
                                break
                            if ate_ok:
                                eats += 1
                            continue
                        runtime.sleep(0.5)
                        continue

                    if bite_hit is None and not early_dialogue:
                        exhausted_recoveries = 0
                        bite_timeouts += 1
                        runtime.log(f"第 {idx} 竿等待 {bite_timeout:.0f}s 未检测到咬钩图标，收竿重抛。", detail=True)
                        retract_cast_and_wait(runtime, adapter, vision)
                        continue

                    exhausted_recoveries = 0
                    reel_outcome = "new_catch" if early_dialogue else "timeout"
                    red_pauses = 0
                    dialogue_catch_frame = frame if early_dialogue else None
                    toast_catch_frames: tuple[Any, ...] = ()
                    if bite_hit is not None:
                        reel_result = run_reel_loop(
                            adapter,
                            vision,
                            capture_frame=runtime.capture,
                            sleep_fn=runtime.sleep,
                            is_stopped=lambda: runtime.stopped,
                            now_fn=task_time.monotonic,
                            detect_dialogue=detector.detect,
                            detect_reticle=(
                                (lambda img: detect_runtime_reticle(coastal_vision, runtime, img))
                                if coastal_vision.reticle_ready
                                else None
                            ),
                            reel_timeout=reel_timeout,
                            allow_background=True,
                        )
                        reel_outcome = reel_result.outcome
                        red_pauses = reel_result.red_events
                        if reel_result.dialogue_frame is not None:
                            dialogue_catch_frame = reel_result.dialogue_frame
                        toast_catch_frames = reel_result.catch_toast_frames

                    if runtime.stopped or reel_outcome == "stopped":
                        stop_reason = "手动停止"
                        return False

                    cast_is_gold = bool(cast_aim_res is not None and getattr(cast_aim_res, "target_is_gold", False))
                    catch_rarity, _ = inspect_catch_toast_rarity(toast_catch_frames)
                    caught_name: str | None = None

                    if reel_outcome == "new_catch":
                        catches += 1
                        if cast_is_gold:
                            gold_catches += 1
                        caught_radiant = False
                        if record_harvest:
                            catch_info = self._record_catch_info(
                                runtime,
                                harvest_counts,
                                dialogue_frame=dialogue_catch_frame,
                                toast_frames=toast_catch_frames,
                                live_fallback=False,
                            )
                            caught_name = catch_info.name
                            caught_radiant = catch_info.is_radiant
                        for _ in range(8):
                            if runtime.stopped:
                                stop_reason = "手动停止"
                                return False
                            runtime.press_key("skip", post_delay=0.45)
                            after = runtime.capture()
                            if vision.tool_tab_ready and vision.is_tool_visible(after):
                                break
                            if detector.detect(after) is None:
                                runtime.sleep(0.35)
                                if detector.detect(runtime.capture()) is None:
                                    break
                        if record_harvest and caught_name is None:
                            fallback_info = self._record_catch_info(runtime, harvest_counts, live_fallback=True)
                            caught_name = fallback_info.name
                            caught_radiant = caught_radiant or fallback_info.is_radiant
                        stats_tracker.record_catch(
                            caught_name,
                            is_gold=cast_is_gold,
                            rarity=catch_rarity,
                            is_radiant=caught_radiant,
                            is_new=True,
                            red_pauses=red_pauses,
                            casts=casts,
                            eats=eats,
                            timeouts=bite_timeouts + reel_failures,
                        )
                    elif reel_outcome == "caught":
                        catches += 1
                        if cast_is_gold:
                            gold_catches += 1
                        caught_radiant = False
                        if record_harvest:
                            if not toast_catch_frames:
                                runtime.sleep(0.25)
                            catch_info = self._record_catch_info(
                                runtime,
                                harvest_counts,
                                toast_frames=toast_catch_frames,
                                live_fallback=not bool(toast_catch_frames),
                            )
                            caught_name = catch_info.name
                            caught_radiant = catch_info.is_radiant
                        stats_tracker.record_catch(
                            caught_name,
                            is_gold=cast_is_gold,
                            rarity=catch_rarity,
                            is_radiant=caught_radiant,
                            is_new=False,
                            red_pauses=red_pauses,
                            casts=casts,
                            eats=eats,
                            timeouts=bite_timeouts + reel_failures,
                        )
                    else:
                        reel_failures += 1

                    self.info_set("抛竿", f"{casts}/{max_casts}")
                    self.info_set("钓获", catches)
                    runtime.sleep(0.55 if (reel_outcome == "caught" and record_harvest) else 0.65)
            finally:
                stats_tracker.finish(
                    status="stopped" if (runtime.stopped or stop_reason == "手动停止") else "completed",
                    stop_reason=stop_reason or ("手动停止" if runtime.stopped else ""),
                    casts=casts,
                    catches=catches,
                    gold_catches=gold_catches,
                    eats=eats,
                    timeouts=bite_timeouts + reel_failures,
                    fish=harvest_counts,
                    meta={"auto_aim": aim_enabled, "target_quality": target_quality, "gold_casts": gold_casts},
                )
                adapter.release()

            eat_note_end = f"，自动进食 {eats} 次" if eats > 0 else ""
            harvest_summary = format_harvest_summary(harvest_counts, catches, fish_rarity=stats_tracker.fish_rarity)
            harvest_note = f"；渔获统计：{harvest_summary}" if harvest_summary else ""
            runtime.log(f"定点自动钓鱼结束：共抛竿 {casts} 次，完成收竿 {catches} 次{eat_note_end}{harvest_note}。")
            return True
