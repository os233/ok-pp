"""夜间半透明红色无效落点的候选检出与模型确认。"""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.vision.coastal_vision import CoastalVision


@pytest.mark.parametrize("label", ["red", "none"])
@pytest.mark.parametrize("merged_prop", [False, True])
@pytest.mark.parametrize("outer_ring", [False, True])
def test_muted_red_reticle_requires_classifier_confirmation(monkeypatch, label, merged_prop, outer_ring):
    frame = np.full((720, 1280, 3), 110, dtype=np.uint8)
    color = tuple(int(x) for x in cv2.cvtColor(np.uint8([[[2, 105, 205]]]), cv2.COLOR_HSV2BGR)[0, 0])
    if outer_ring:
        for angle in range(0, 360, 30):
            cv2.ellipse(frame, (650, 300), (30, 21), 0, angle, angle + 19, color, 3)
    cv2.fillPoly(frame, [np.int32([(650, 292), (653, 298), (660, 300), (653, 303),
                                 (650, 309), (647, 303), (640, 300), (647, 298)])], color)
    if merged_prop:
        # 灯笼与红圈在候选膨胀阶段粘连，整块外接框不再对应准星中心。
        cv2.rectangle(frame, (635, 246), (665, 278), color, -1)
    classifier = SimpleNamespace(classify=lambda *_args, **_kw: SimpleNamespace(label=label, confidence=0.96))
    monkeypatch.setattr("src.vision.coastal_vision.get_reticle_classifier", lambda: classifier)
    vision = CoastalVision()
    vision._bobber_templates.clear()
    vision._bobber_templates_half.clear()
    hit = vision.detect_cast_reticle(frame)
    if label == "none" or not outer_ring:
        assert hit is None
    else:
        assert hit is not None and hit.state == "red"
        assert abs(hit.cx - 650) <= 2 and abs(hit.cy - 300) <= 2
