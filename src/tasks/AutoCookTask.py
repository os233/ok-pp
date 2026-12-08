"""《星布谷地》安全自动做菜任务（双层品质保护 + 三段式动画加速 + 三模式后台兼容）。

双层防护机制防止消耗紫色（特优）或金色（顶级）食材：
1. 点击「开始烹饪」前：连续两帧稳态检测右侧全部圆形食材槽外环底色，仅放行普通灰底或蓝色底色；
2. 点击「开始烹饪」后：实时拦截「本次烹饪会使用高品质的食材，是否确认？」弹窗，自动点击「取消」并安全停机。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from qfluentwidgets import FluentIcon

from src.runtime.pp_runtime import PPRuntime
from src.runtime.task_clock import bind_task_clock, task_time
from src.tasks.BasePPTask import BasePPTask
from src.tasks.ClaimTasks import _return_to_main_hud
from src.vision.cooking_vision import (
    SAFE_CONTINUE_CLICK,
    CookingSkipController,
    CookingVision,
)

GROUP_LIFE = "生活与寻路"

POST_RETURN_SETTLE_SEC = 0.35
DOUBLE_CHECK_INTERVAL_SEC = 0.14
POST_CLICK_POLL_INTERVAL_SEC = 0.10
STAGE2_POLL_INTERVAL_SEC = 0.05
POST_CLICK_MODAL_WAIT_SEC = 4.5
POST_CLICK_RETRY_AFTER_SEC = 1.8
ROUND_CLEAR_TIMEOUT_SEC = 22.0
START_UI_WAIT_TIMEOUT_SEC = 3.0
SKIP_COOLDOWN_SEC = 0.18
REWARD_COOLDOWN_SEC = 0.40
STAGE2_COOLDOWN_SEC = 0.06

COOK_ROUNDS_OPTIONS: dict[str, int] = {
    "不限轮数（直至材料耗尽或出现高品质食材）": 0,
    "最多 5 轮": 5,
    "最多 10 轮": 10,
    "最多 20 轮": 20,
    "最多 50 轮": 50,
}


@dataclass(frozen=True)
class AutoCookResult:
    """安全自动做菜运行汇总结果。"""

    succeeded: bool
    rounds: int
    stop_reason: str
    hq_cancels: int
    esc_presses: int


def _slot_block_message(reason: str) -> str:
    messages = {
        "purple_slot": "检测到紫色（特优）食材已进入右侧槽位，为防误消耗已安全停机。",
        "gold_slot": "检测到金色（顶级）食材已进入右侧槽位，为防误消耗已安全停机。",
        "no_slots": "未检测到右侧食材槽位，为防误消耗已安全停机。",
        "unknown_slot": "右侧食材槽位底色未能确认为普通或蓝色品质（可能材料不足、槽位遮挡或高阶品质），为防误消耗已安全停机。",
    }
    return messages.get(reason, "右侧食材槽位未通过普通/蓝色品质校验，已安全停机。")


def _dismiss_hq_warning(
    runtime: PPRuntime,
    vision: CookingVision,
    cancel_point: tuple[int, int],
) -> None:
    runtime.click(cancel_point[0], cancel_point[1], post_delay=0.35)
    if runtime.stopped:
        return
    check_frame = runtime.capture(stop_on_bad_frame=False)
    still_open = vision.detect_high_quality_warning(check_frame, allow_structural_fallback=True)
    if still_open is not None and not runtime.stopped:
        runtime.click(still_open.cancel_point[0], still_open.cancel_point[1], post_delay=0.35)


def run_auto_cook_loop(
    runtime: PPRuntime,
    vision: CookingVision,
    *,
    max_rounds: int = 0,
    settle_sec: float = POST_RETURN_SETTLE_SEC,
    double_check_sec: float = DOUBLE_CHECK_INTERVAL_SEC,
    poll_sec: float = POST_CLICK_POLL_INTERVAL_SEC,
    start_wait_sec: float = START_UI_WAIT_TIMEOUT_SEC,
    post_click_timeout_sec: float = POST_CLICK_MODAL_WAIT_SEC,
    retry_after_sec: float = POST_CLICK_RETRY_AFTER_SEC,
    round_clear_timeout_sec: float = ROUND_CLEAR_TIMEOUT_SEC,
) -> AutoCookResult:
    """在活动 ``PPRuntime`` 上执行双层防护安全自动做菜状态机。"""
    if not vision.auto_cook_ready:
        runtime.log("缺少自动做菜识别模板（assets/vision/exploration/cook_*.png），任务无法启动。")
        return AutoCookResult(False, 0, "missing_templates", 0, 0)

    rounds = 0
    hq_cancels = 0
    esc_presses = 0
    stop_reason = ""
    limit_desc = f"上限 {max_rounds} 轮" if max_rounds > 0 else "不限轮数"
    runtime.log(f"自动做菜已启动（{limit_desc}；仅普通/蓝色底色放行，高品质弹窗自动取消并安全停机）。")

    start_deadline = task_time.monotonic() + max(0.2, start_wait_sec)
    preflight_ctrl = CookingSkipController(
        vision,
        require_menu_gate=False,
        skip_cooldown=SKIP_COOLDOWN_SEC,
        stage2_cooldown=STAGE2_COOLDOWN_SEC,
        reward_cooldown=REWARD_COOLDOWN_SEC,
    )
    next_esc_at = 0.0
    while not runtime.stopped:
        frame = runtime.capture(stop_on_bad_frame=False)
        hq = vision.detect_high_quality_warning(frame, allow_structural_fallback=False)
        if hq is not None:
            hq_cancels += 1
            runtime.log("当前已弹出高品质食材确认提醒，正在点击「取消」并安全停机。")
            _dismiss_hq_warning(runtime, vision, hq.cancel_point)
            return AutoCookResult(True, rounds, "hq_warning_modal", hq_cancels, esc_presses)

        btn = vision.detect_cook_button(frame)
        if btn is not None:
            break

        now = task_time.monotonic()
        decision = preflight_ctrl.step(
            frame,
            now,
            tab_visible=False,
            foreground=True,
            allow_standalone_reward=True,
            check_menu_guards=False,
        )
        if decision.action == "esc":
            if now >= next_esc_at:
                if decision.kind == "skip":
                    runtime.press_key("esc", post_delay=0.08)
                else:
                    post_delay = 0.02 if decision.kind == "stage2" else 0.08
                    runtime.click(SAFE_CONTINUE_CLICK[0], SAFE_CONTINUE_CLICK[1], post_delay=post_delay)
                esc_presses += 1
                now_done = task_time.monotonic()
                preflight_ctrl.on_acted(decision, now_done)
                next_esc_at = now_done + decision.cooldown
                if decision.kind != "stage2":
                    start_deadline = max(start_deadline, now_done + 4.0)
            runtime.sleep(min(poll_sec, STAGE2_POLL_INTERVAL_SEC) if preflight_ctrl.phase == "stage2" else poll_sec)
            continue
        if decision.kind in ("reward_fade", "reward_closing"):
            runtime.sleep(min(poll_sec, STAGE2_POLL_INTERVAL_SEC) if decision.kind == "reward_fade" else poll_sec)
            continue

        if now >= start_deadline:
            runtime.log("未检测到烹饪界面与「开始烹饪」按钮，请先在灶台打开烹饪界面并选好菜谱后再启动。")
            return AutoCookResult(False, rounds, "cooking_ui_not_found", hq_cancels, esc_presses)
        runtime.sleep(poll_sec)

    while not runtime.stopped:
        if max_rounds > 0 and rounds >= max_rounds:
            stop_reason = "max_rounds_reached"
            runtime.log(f"已完成设定的 {rounds} 轮自动做菜，任务安全结束。")
            break

        frame1 = runtime.capture(stop_on_bad_frame=False)
        hq1 = vision.detect_high_quality_warning(frame1, allow_structural_fallback=False)
        if hq1 is not None:
            hq_cancels += 1
            runtime.log("检测到高品质食材确认弹窗，正在点击「取消」并安全停机。")
            _dismiss_hq_warning(runtime, vision, hq1.cancel_point)
            stop_reason = "hq_warning_modal"
            break

        btn1 = vision.detect_cook_button(frame1)
        if btn1 is None:
            if double_check_sec > 0:
                runtime.sleep(double_check_sec)
                if runtime.stopped:
                    break
            frame1 = runtime.capture(stop_on_bad_frame=False)
            hq1_retry = vision.detect_high_quality_warning(frame1, allow_structural_fallback=False)
            if hq1_retry is not None:
                hq_cancels += 1
                runtime.log("检测到高品质食材确认弹窗，正在点击「取消」并安全停机。")
                _dismiss_hq_warning(runtime, vision, hq1_retry.cancel_point)
                stop_reason = "hq_warning_modal"
                break
            btn1 = vision.detect_cook_button(frame1)
        if btn1 is None:
            stop_reason = "cooking_ui_closed"
            runtime.log(f"烹饪界面已关闭或离开（已完成 {rounds} 轮），自动做菜安全停止。")
            break
        if not btn1.enabled:
            stop_reason = "ingredients_exhausted"
            runtime.log(f"「开始烹饪」按钮当前不可用（材料已耗尽或未满足配方，共完成 {rounds} 轮），自动做菜安全停止。")
            break

        report1 = vision.inspect_slots(frame1)
        if not report1.safe_normal_only:
            if report1.blocked_reason == "no_slots":
                runtime.sleep(double_check_sec)
                if runtime.stopped:
                    break
                frame1 = runtime.capture(stop_on_bad_frame=False)
                report1 = vision.inspect_slots(frame1)
            if not report1.safe_normal_only:
                stop_reason = report1.blocked_reason
                runtime.log(f"{_slot_block_message(report1.blocked_reason)}（已完成 {rounds} 轮）")
                break

        if double_check_sec > 0:
            runtime.sleep(double_check_sec)
            if runtime.stopped:
                break
        frame2 = runtime.capture(stop_on_bad_frame=False)
        hq2 = vision.detect_high_quality_warning(frame2, allow_structural_fallback=False)
        if hq2 is not None:
            hq_cancels += 1
            runtime.log("检测到高品质食材确认弹窗，正在点击「取消」并安全停机。")
            _dismiss_hq_warning(runtime, vision, hq2.cancel_point)
            stop_reason = "hq_warning_modal"
            break

        btn2 = vision.detect_cook_button(frame2)
        if btn2 is None or not btn2.enabled:
            stop_reason = "ingredients_exhausted" if btn2 is not None else "cooking_ui_closed"
            runtime.log(f"确认帧检测到烹饪按钮不可用或界面关闭（已完成 {rounds} 轮），自动做菜安全停止。")
            break

        report2 = vision.inspect_slots(frame2)
        if not report2.safe_normal_only:
            stop_reason = report2.blocked_reason
            runtime.log(f"{_slot_block_message(report2.blocked_reason)}（已完成 {rounds} 轮）")
            break

        click_pt = btn2.click_point
        runtime.click(click_pt[0], click_pt[1], post_delay=0.18)

        click_started = task_time.monotonic()
        round_deadline = click_started + max(post_click_timeout_sec, round_clear_timeout_sec)
        click_retries = 0
        left_main_screen = False
        seen_cook_overlay = False
        skip_ctrl = CookingSkipController(
            vision,
            require_menu_gate=True,
            skip_cooldown=SKIP_COOLDOWN_SEC,
            stage2_cooldown=STAGE2_COOLDOWN_SEC,
            reward_cooldown=REWARD_COOLDOWN_SEC,
        )
        skip_ctrl.arm_from_cook_menu(click_started)
        next_esc_at = 0.0
        round_finished = False
        aborted = False

        while not runtime.stopped:
            now = task_time.monotonic()
            frame = runtime.capture(stop_on_bad_frame=False)

            hq = vision.detect_high_quality_warning(frame, allow_structural_fallback=True)
            if hq is not None:
                hq_cancels += 1
                runtime.log(f"触发高品质食材确认弹窗兜底（共完成 {rounds} 轮），正在点击「取消」并安全停机。")
                _dismiss_hq_warning(runtime, vision, hq.cancel_point)
                stop_reason = "hq_warning_modal"
                aborted = True
                break

            btn = vision.detect_cook_button(frame)
            if btn is not None and (left_main_screen or seen_cook_overlay):
                rounds += 1
                runtime.log(f"已完成第 {rounds} 轮烹饪。", detail=(rounds > 1 and rounds % 5 != 0))
                if settle_sec > 0:
                    runtime.sleep(settle_sec)
                round_finished = True
                break

            if btn is None:
                left_main_screen = True
                decision = skip_ctrl.step(
                    frame,
                    now,
                    tab_visible=False,
                    foreground=True,
                    allow_standalone_reward=True,
                    check_menu_guards=False,
                )
                if decision.action == "esc":
                    seen_cook_overlay = True
                    if now >= next_esc_at:
                        if decision.kind == "skip":
                            runtime.press_key("esc", post_delay=0.08)
                        else:
                            post_delay = 0.02 if decision.kind == "stage2" else 0.08
                            runtime.click(SAFE_CONTINUE_CLICK[0], SAFE_CONTINUE_CLICK[1], post_delay=post_delay)
                        esc_presses += 1
                        now_done = task_time.monotonic()
                        skip_ctrl.on_acted(decision, now_done)
                        next_esc_at = now_done + decision.cooldown
                        if decision.kind != "stage2":
                            round_deadline = max(round_deadline, now_done + 10.0)
                    step_sleep = (
                        min(poll_sec, STAGE2_POLL_INTERVAL_SEC)
                        if skip_ctrl.phase == "stage2"
                        else poll_sec
                    )
                    runtime.sleep(step_sleep)
                    continue
                if decision.kind in ("reward_fade", "reward_closing"):
                    seen_cook_overlay = True
                    step_sleep = (
                        min(poll_sec, STAGE2_POLL_INTERVAL_SEC)
                        if decision.kind == "reward_fade"
                        else poll_sec
                    )
                    runtime.sleep(step_sleep)
                    continue
            else:
                if not btn.enabled:
                    stop_reason = "ingredients_exhausted"
                    runtime.log(f"「开始烹饪」按钮变为不可用（已完成 {rounds} 轮），自动做菜安全停止。")
                    aborted = True
                    break
                if now - click_started >= retry_after_sec:
                    if click_retries < 1:
                        recheck = vision.inspect_slots(frame)
                        if not recheck.safe_normal_only:
                            stop_reason = recheck.blocked_reason
                            runtime.log(f"{_slot_block_message(recheck.blocked_reason)}（已完成 {rounds} 轮）")
                            aborted = True
                            break
                        click_retries += 1
                        click_started = now
                        runtime.click(btn.click_point[0], btn.click_point[1], post_delay=0.18)
                        continue
                    stop_reason = "cook_start_no_response"
                    runtime.log(
                        f"点击「开始烹饪」后未进入烹饪（可能背包已满或配方不可制作，已完成 {rounds} 轮），自动做菜安全停止。"
                    )
                    aborted = True
                    break

            if now >= round_deadline:
                stop_reason = "round_timeout"
                runtime.log(f"等待本轮烹饪结算超时（已完成 {rounds} 轮），自动做菜安全停止。")
                aborted = True
                break

            if not left_main_screen and now - click_started >= post_click_timeout_sec:
                stop_reason = "cook_start_no_response"
                runtime.log(f"等待进入烹饪超时（已完成 {rounds} 轮），自动做菜安全停止。")
                aborted = True
                break

            runtime.sleep(poll_sec)

        if aborted or not round_finished:
            break

    if runtime.stopped and not stop_reason:
        stop_reason = "manual_stop"
        runtime.log(f"自动做菜已手动停止（共完成 {rounds} 轮）。")

    return AutoCookResult(
        succeeded=stop_reason not in {"cook_start_no_response", "round_timeout"},
        rounds=rounds,
        stop_reason=stop_reason,
        hq_cancels=hq_cancels,
        esc_presses=esc_presses,
    )


class AutoCookTask(BasePPTask):
    """独立任务：安全自动做菜。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.name = "自动做菜"
        self.description = "在灶台选好菜谱后自动循环烹饪并跳过演出；严防消耗紫/金高品质食材，弹窗自动取消停机"
        self.group_name = GROUP_LIFE
        self.group_icon = FluentIcon.GLOBE
        self.icon = FluentIcon.CAFE
        self.default_config.update(
            {
                "最大烹饪轮数": "不限轮数（直至材料耗尽或出现高品质食材）",
            }
        )
        self.config_description.update(
            {
                "最大烹饪轮数": "达到指定轮数或遇高品质食材/材料耗尽时自动停机",
            }
        )
        self.config_type["最大烹饪轮数"] = {
            "type": "drop_down",
            "options": list(COOK_ROUNDS_OPTIONS.keys()),
        }

    def run(self) -> bool:
        rounds_label = str(self.config.get("最大烹饪轮数") or "")
        max_rounds = COOK_ROUNDS_OPTIONS.get(rounds_label, 0)
        with bind_task_clock(self):
            runtime = PPRuntime(self, allow_background=True)
            vision = CookingVision()
            try:
                res = run_auto_cook_loop(runtime, vision, max_rounds=max_rounds)
                self.info_set("已完成轮数", res.rounds)
                self.info_set("结束原因", res.stop_reason or "完成")
                if not runtime.stopped and res.stop_reason in {"max_rounds_reached", "ingredients_exhausted"}:
                    returned = _return_to_main_hud(runtime)
                    self.info_set("返回大世界", "已确认" if returned else "未确认")
                    return res.succeeded and returned
                return res.succeeded
            finally:
                runtime.release()
