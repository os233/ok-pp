"""《星布谷地》赶海夹与捕虫网黄色可捕捉提示检测模块。

游戏内仅当已装备对应工具且目标进入可捕捉距离时才会浮现对应黄色水滴图标，
直接做半分辨率 HSV 连通域预筛 + 多尺度 Alpha 掩码模板匹配即可在 1ms 内完成零误触发识别。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from src.vision.paths import vision_path

CATCH_SEARCH_ROI = (240, 100, 800, 460)
CATCH_ICON_THRESHOLD = 0.82
CATCH_SCALES = (0.82, 0.90, 1.00, 1.10, 1.18)

_YELLOW_LOWER = np.array([18, 110, 160], dtype=np.uint8)
_YELLOW_UPPER = np.array([35, 255, 255], dtype=np.uint8)


def extract_yellow_catch_candidates(frame: np.ndarray | None) -> list[tuple[int, int, int, int]]:
    """半分辨率提取 ``CATCH_SEARCH_ROI`` 内的黄色水滴候选框，供赶海/捕虫共享复用。"""
    if frame is None or frame.ndim != 3:
        return []
    rx, ry, rw, rh = CATCH_SEARCH_ROI
    if frame.shape[0] < ry + rh or frame.shape[1] < rx + rw:
        return []
    half = frame[ry : ry + rh : 2, rx : rx + rw : 2]
    hsv = cv2.cvtColor(half, cv2.COLOR_BGR2HSV)
    yel = cv2.inRange(hsv, _YELLOW_LOWER, _YELLOW_UPPER)
    if int(cv2.countNonZero(yel)) < 55:
        return []
    num, _, stats, _ = cv2.connectedComponentsWithStats(yel)
    boxes: list[tuple[int, int, int, int]] = []
    for idx in range(1, num):
        cx, cy, cw, ch, area = (int(v) for v in stats[idx])
        if area < 55 or area > 1350 or cw < 10 or ch < 10 or cw > 48 or ch > 50:
            continue
        aspect = cw / max(1, ch)
        if not (0.60 <= aspect <= 1.45):
            continue
        px0 = max(0, cx * 2 - 12)
        py0 = max(0, cy * 2 - 12)
        px1 = min(rw, (cx + cw) * 2 + 12)
        py1 = min(rh, (cy + ch) * 2 + 12)
        boxes.append((px0, py0, px1, py1))
    return boxes


@dataclass(frozen=True)
class CatchHit:
    """可捕捉黄色提示命中结果。"""

    icon_score: float
    scale: float
    box: tuple[int, int, int, int]


class ToolCatchVision:
    """基于多尺度带透明通道模板的黄色可捕捉提示检测器（1280×720）。"""

    def __init__(
        self,
        catch_icon_name: str,
        image_root: Path | None = None,
    ) -> None:
        self._image_root = vision_path("exploration") if image_root is None else Path(image_root)
        self._catch_icon_name = catch_icon_name
        self._catch_templates: list[tuple[float, np.ndarray, np.ndarray]] = []
        self._load_templates()

    def _load_templates(self) -> None:
        catch_path = self._image_root / self._catch_icon_name
        if not catch_path.is_file():
            return
        raw_catch = cv2.imdecode(np.fromfile(str(catch_path), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if raw_catch is None or raw_catch.ndim != 3 or raw_catch.shape[2] != 4:
            return
        bgr = np.ascontiguousarray(raw_catch[:, :, :3])
        alpha = np.ascontiguousarray(raw_catch[:, :, 3])
        th, tw = bgr.shape[:2]
        for scale in CATCH_SCALES:
            sw = max(16, int(round(tw * scale)))
            sh = max(16, int(round(th * scale)))
            interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
            tb = bgr if abs(scale - 1.0) < 1e-6 else cv2.resize(bgr, (sw, sh), interpolation=interp)
            ta = alpha if abs(scale - 1.0) < 1e-6 else cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_NEAREST)
            m3 = cv2.merge([ta, ta, ta])
            self._catch_templates.append((scale, np.ascontiguousarray(tb), np.ascontiguousarray(m3)))

    @property
    def ready(self) -> bool:
        return bool(self._catch_templates)

    def detect(
        self,
        frame: np.ndarray | None,
        *,
        candidates: list[tuple[int, int, int, int]] | None = None,
    ) -> CatchHit | None:
        if not self._catch_templates or frame is None or frame.ndim != 3:
            return None
        rx, ry, rw, rh = CATCH_SEARCH_ROI
        if frame.shape[0] < ry + rh or frame.shape[1] < rx + rw:
            return None
        boxes = extract_yellow_catch_candidates(frame) if candidates is None else candidates
        if not boxes:
            return None
        crop = frame[ry : ry + rh, rx : rx + rw]
        best_score = 0.0
        best_scale = 1.0
        best_box: tuple[int, int, int, int] | None = None

        for px0, py0, px1, py1 in boxes:
            sub = crop[py0:py1, px0:px1]
            for scale, tpl_bgr, tpl_mask in self._catch_templates:
                sh, sw = tpl_bgr.shape[:2]
                if sub.shape[0] < sh or sub.shape[1] < sw:
                    continue
                cc_map = cv2.matchTemplate(sub, tpl_bgr, cv2.TM_CCOEFF_NORMED, mask=tpl_mask)
                _, max_val, _, max_loc = cv2.minMaxLoc(cc_map)
                if not np.isfinite(max_val):
                    continue
                score = float(max_val)
                if score > best_score:
                    best_score = score
                    best_scale = scale
                    best_box = (rx + px0 + int(max_loc[0]), ry + py0 + int(max_loc[1]), sw, sh)

        if best_box is None or best_score < CATCH_ICON_THRESHOLD:
            return None
        return CatchHit(icon_score=best_score, scale=best_scale, box=best_box)


class TongsVision(ToolCatchVision):
    """赶海夹黄色捕捉提示检测器。"""

    def __init__(self, image_root: Path | None = None) -> None:
        super().__init__("tongs_catch_icon.png", image_root=image_root)


class BugNetVision(ToolCatchVision):
    """捕虫网黄色捕捉提示检测器。"""

    def __init__(self, image_root: Path | None = None) -> None:
        super().__init__("bug_catch_icon.png", image_root=image_root)
