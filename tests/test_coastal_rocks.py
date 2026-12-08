"""石礁主动避障的几何、颜色与时间判定回归。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

from src.tasks import _coastal_fishing_engine as engine_module
from src.tasks._coastal_fishing_engine import CoastalFishingEngine
from src.vision.coastal_vision import analyze_rock_obstacle, coastal_forward_progress


def _scene(box=(430, 160, 300, 160), *, hsv=(107, 140, 100)):
    frame = np.full((720, 1280, 3), (65, 90, 120), np.uint8)
    ocean = np.zeros((720, 1280), np.uint8)
    ocean[:, 800:] = 255
    frame[:, 800:] = (110, 100, 5)
    color = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0]
    x, y, w, h = box
    frame[y:y + h, x:x + w] = color
    return frame, ocean


def test_large_near_rock_blocks_travel_corridor():
    frame, ocean = _scene()
    state = analyze_rock_obstacle(frame, ocean_mask=ocean)
    assert state.detected
    assert state.near_px >= 1800


@pytest.mark.parametrize("box", [(200, 140, 200, 220), (480, 90, 250, 100), (580, 290, 35, 30)])
def test_off_path_distant_and_small_rocks_do_not_turn(box):
    frame, ocean = _scene(box)
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean).detected


@pytest.mark.parametrize("hsv", [(94, 245, 160), (20, 120, 160), (60, 160, 100), (100, 10, 250)])
def test_water_sand_grass_and_foam_do_not_become_rocks(hsv):
    frame, ocean = _scene(hsv=hsv)
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean).detected


def test_ocean_mask_excludes_underwater_blue_gray_patch():
    frame, ocean = _scene()
    ocean[160:320, 430:730] = 255
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean).detected


def test_uniform_gray_ground_is_not_a_raised_obstacle():
    frame, ocean = _scene()
    frame[:, :800] = (90, 90, 90)
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean).detected


@pytest.mark.parametrize("width", [300, 420, 520])
def test_gray_ground_ending_at_player_feet_is_not_cut_into_a_fake_rock(width):
    frame, ocean = _scene(box=(430, 90, width, 380), hsv=(0, 0, 100))
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean).detected


def test_gray_ground_does_not_hide_a_separate_boulder_in_front():
    frame, ocean = _scene()
    frame[350:470, 520:760] = (100, 100, 100)
    assert analyze_rock_obstacle(frame, ocean_mask=ocean).detected


@pytest.mark.parametrize("probe_result", ["ocean", "ocean_lost"])
def test_water_boundary_and_lost_coast_are_not_reported_as_rock_failure(monkeypatch, probe_result):
    frame, ocean = _scene()
    runtime = MagicMock(stopped=False)
    runtime.capture.side_effect = [frame] * 3 + [StopIteration("结束有界探路场景")]
    runtime._foreground_input.return_value.bindings = {"forward": "w"}
    monkeypatch.setattr(engine_module, "FishingVision", lambda: SimpleNamespace(tool_tab_ready=False))
    monkeypatch.setattr(engine_module, "DialogueDetector", lambda: SimpleNamespace(detect=lambda _f: None))
    monkeypatch.setattr(engine_module, "segment_open_ocean", lambda *_a, **_kw: ocean)
    monkeypatch.setattr(engine_module, "segment_coastal_scene", lambda *_a, **_kw: (ocean, np.zeros_like(ocean)))
    monkeypatch.setattr(engine_module, "detect_ocean_side", lambda *_a, **_kw: "right")
    engine = CoastalFishingEngine()
    engine._pitch_to_top_down = MagicMock()
    engine._walk_guarded = MagicMock(return_value=probe_result)
    engine._try_smooth_turn_with_streak = MagicMock()
    with pytest.raises(StopIteration, match="结束有界探路场景"):
        engine.execute(runtime, {"patrol_only": True, "patrol_profile": "contour_2d_walk"})
    engine._try_smooth_turn_with_streak.assert_not_called()
    assert not any("石礁掉头失败" in str(call) for call in runtime.log.call_args_list)


def test_mirrored_coast_has_same_rock_decision():
    frame, ocean = _scene()
    assert analyze_rock_obstacle(frame[:, ::-1].copy(), ocean_mask=ocean[:, ::-1].copy()).detected


def test_gray_pier_keeps_existing_pier_bypass_route():
    frame, ocean = _scene(hsv=(0, 20, 100))
    pier = np.zeros_like(ocean)
    pier[160:320, 430:730] = 255
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean, pier_mask=pier).detected


def test_pier_context_excludes_gray_roof_outside_the_deck_mask():
    frame, ocean = _scene()
    pier = np.zeros_like(ocean)
    pier[300:600, 400:850] = 255
    assert not analyze_rock_obstacle(frame, ocean_mask=ocean, pier_mask=pier).detected


@pytest.mark.parametrize("stop_after_first", [False, True])
@pytest.mark.parametrize("blocked", [False, True])
@pytest.mark.parametrize("sliding", [False, True])
def test_patrol_confirms_rock_then_stops_on_failed_turn_and_releases(
    monkeypatch, stop_after_first, blocked, sliding,
):
    frame, ocean = _scene()
    now = [10.0]
    runtime = MagicMock()
    runtime.stopped = False
    runtime.capture.return_value = frame
    capture_count = 4 if blocked and sliding else 3
    runtime.capture.side_effect = [frame] * capture_count + [AssertionError("候选判定未按预期结束")]
    def sleep(seconds):
        now[0] += seconds
        if stop_after_first:
            runtime.stopped = True

    runtime.sleep.side_effect = sleep
    adapter = runtime._foreground_input.return_value
    adapter.bindings = {"forward": "w"}
    monkeypatch.setattr(engine_module.task_time, "monotonic", lambda: now[0])
    monkeypatch.setattr(engine_module, "FishingVision", lambda: SimpleNamespace(tool_tab_ready=False))
    monkeypatch.setattr(engine_module, "DialogueDetector", lambda: SimpleNamespace(detect=lambda _f: None))
    monkeypatch.setattr(engine_module, "segment_open_ocean", lambda *_a, **_kw: ocean)
    monkeypatch.setattr(engine_module, "segment_coastal_scene", lambda *_a, **_kw: (ocean, np.zeros_like(ocean)))
    monkeypatch.setattr(engine_module, "detect_ocean_side", lambda *_a, **_kw: "right")
    engine = CoastalFishingEngine()
    engine._pitch_to_top_down = MagicMock()
    def probe(*_a, **_kw):
        if not blocked:
            runtime.stopped = True
        return "stalled" if blocked and not sliding else "done"

    engine._walk_guarded = MagicMock(side_effect=probe)
    monkeypatch.setattr(engine_module, "coastal_forward_progress", lambda *_a, **_k: (0.9, 0.0), raising=False)
    engine._try_smooth_turn_with_streak = MagicMock(return_value=("fallback", "right", 0))
    engine._turn_around = MagicMock(return_value="left")
    engine._last_turnaround_found_coast = False
    engine._reacquire_lost_coast = MagicMock(return_value=(None, False))
    result = engine.execute(runtime, {"patrol_only": True, "patrol_profile": "contour_2d_walk"})
    if stop_after_first or not blocked:
        engine._try_smooth_turn_with_streak.assert_not_called()
        assert runtime.capture.call_count == (2 if stop_after_first else 3)
    else:
        assert result is False
        engine._try_smooth_turn_with_streak.assert_called_once()
        assert engine._try_smooth_turn_with_streak.call_args.kwargs["label"] == "前方石礁"
        assert runtime.capture.call_count == capture_count
    adapter._down.assert_not_called()
    adapter.release.assert_called_once()


def test_turnaround_never_accepts_best_heading_still_blocked_by_rock(monkeypatch):
    frame, ocean = _scene()
    runtime = MagicMock(stopped=False)
    runtime.capture.return_value = frame
    monkeypatch.setattr(engine_module, "segment_open_ocean", lambda *_a, **_k: ocean)
    monkeypatch.setattr(engine_module, "extend_ocean_with_surf", lambda _f, mask: mask)
    monkeypatch.setattr(engine_module, "detect_ocean_side", lambda *_a, **_k: "left")
    coast = SimpleNamespace(has_ahead_coast=True, steer_err_x=0, front_ocean_ratio=0.1, inland_ocean_ratio=0.1)
    monkeypatch.setattr(engine_module, "analyze_coastline", lambda *_a, **_k: coast)
    engine = CoastalFishingEngine()
    engine._walk_guarded = MagicMock()
    engine._pitch_to_top_down = MagicMock()
    engine._turn_around(runtime, MagicMock(), "right", desired_offset_px=45)
    assert engine._last_turnaround_found_coast is False


def test_reacquire_does_not_invent_a_side_when_only_front_ocean_is_visible(monkeypatch):
    frame, ocean = _scene()
    runtime = MagicMock(stopped=False)
    runtime.capture.return_value = frame
    monkeypatch.setattr(engine_module, "segment_coastal_scene", lambda *_a, **_k: (ocean, np.zeros_like(ocean)))
    monkeypatch.setattr(engine_module, "detect_ocean_side", lambda *_a, **_k: None)
    engine = CoastalFishingEngine()
    engine._walk_guarded = MagicMock(return_value="stalled")
    engine._pitch_to_top_down = MagicMock()
    side, ok = engine._reacquire_lost_coast(runtime, MagicMock(), "right", desired_offset_px=45, allow_map_return=False)
    assert (side, ok) == (None, False)


@pytest.mark.parametrize(("error", "accepted"), [(186, True), (215, True), (216, False)])
@pytest.mark.parametrize(("gray_candidate", "progress"), [(False, 0), (True, 8), (True, 0)])
@pytest.mark.parametrize("corridor_water", [0.22, 0.28, 0.29])
def test_rock_postcheck_respects_existing_smooth_turn_alignment_tolerance(
    monkeypatch, error, accepted, gray_candidate, progress, corridor_water,
):
    blocked, ocean = _scene()
    clear, _ = _scene(box=(430, 160, 300, 160) if gray_candidate else (200, 140, 180, 150))
    clear = clear[:, ::-1].copy()
    clear_ocean = ocean[:, ::-1].copy()
    runtime = MagicMock(stopped=False)
    runtime.capture.side_effect = [blocked, blocked, blocked, clear, clear]
    runtime._foreground_input.return_value.bindings = {"forward": "w"}
    monkeypatch.setattr(engine_module, "FishingVision", lambda: SimpleNamespace(tool_tab_ready=False))
    monkeypatch.setattr(engine_module, "DialogueDetector", lambda: SimpleNamespace(detect=lambda _f: None))
    monkeypatch.setattr(engine_module, "segment_open_ocean", lambda *_a, **_k: ocean)
    monkeypatch.setattr(engine_module, "segment_coastal_scene", lambda frame, **_k: (
        clear_ocean if frame is clear else ocean, np.zeros_like(ocean),
    ))

    def side(frame, **_kw):
        if frame is clear:
            return "left"
        return "right"

    monkeypatch.setattr(engine_module, "detect_ocean_side", side)
    monkeypatch.setattr(engine_module, "coastal_forward_progress", lambda *_a, **_k: (0.9, progress))

    def on_log(message, **_kw):
        if message.startswith("石礁掉头复核通过"):
            runtime.stopped = True

    runtime.log.side_effect = on_log
    # 远景海比很高仍可能有可走的近端沙滩，掉头复核应沿用真实行走走廊。
    monkeypatch.setattr(engine_module, "_ahead_corridor_water_ratio", lambda _o: corridor_water)
    coast = SimpleNamespace(ocean_ratio=0.2, has_ahead_coast=True, steer_err_x=error,
                            front_ocean_ratio=0.83, inland_ocean_ratio=0.0)
    monkeypatch.setattr(engine_module, "analyze_coastline", lambda *_a, **_k: coast)
    engine = CoastalFishingEngine()
    engine._pitch_to_top_down = MagicMock()
    engine._try_smooth_turn_with_streak = MagicMock(return_value=("smooth_turned", "left", 0))
    engine._walk_guarded = MagicMock(side_effect=["stalled", "done"])
    expected = accepted and corridor_water <= 0.28 and (not gray_candidate or progress > 1)
    assert engine.execute(runtime, {"patrol_only": True, "patrol_profile": "contour_2d_walk"}) is expected
    engine._try_smooth_turn_with_streak.assert_called_once()
    runtime._foreground_input.return_value.release.assert_called_once()


def test_guarded_probe_rejected_movement_releases_only_accepted_keys():
    runtime = MagicMock(stopped=False)
    runtime.capture.return_value = np.ones((720, 1280, 3), np.uint8)
    adapter = MagicMock()
    adapter.bindings = {"forward": "w", "left": "a"}
    adapter._down.side_effect = [True, False]
    result = CoastalFishingEngine._walk_guarded(runtime, adapter, ("forward", "left"), 0.72)
    assert result == "stopped"
    runtime.sleep.assert_not_called()
    adapter._up.assert_called_once_with("w")


@pytest.mark.parametrize("ocean_side", ["left", "right"])
@pytest.mark.parametrize(("dx", "dy"), [(-30, -3), (0, 8)])
def test_forward_registration_distinguishes_side_slip_from_walking(ocean_side, dx, dy):
    noise = np.random.default_rng(7).integers(40, 180, (720, 1280), np.uint8)
    gray = cv2.GaussianBlur(noise, (3, 3), 0)
    before = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    after = cv2.warpAffine(before, np.float32([[1, 0, dx], [0, 1, dy]]), (1280, 720))
    response, forward_px = coastal_forward_progress(before, after, ocean_side=ocean_side)
    assert response >= 0.4
    assert forward_px == pytest.approx(dy, abs=1)


def test_flat_shore_is_not_confident_motion_evidence():
    before = np.full((720, 1280, 3), 100, np.uint8)
    response, _ = coastal_forward_progress(before, before.copy(), ocean_side="right")
    assert response < 0.4
