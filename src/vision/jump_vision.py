"""《星布谷地》右侧跳跃/翻越提示（黄色圆形 `[Space]` 按钮）检测模块。"""

from __future__ import annotations

import cv2
import numpy as np

# 1280×720 坐标系下右侧亮黄色圆形跳跃图标区域
JUMP_PROMPT_ROI = (1170, 420, 100, 110)


def has_jump_prompt(frame: np.ndarray | None) -> bool:
    """检测画面右侧是否出现可翻越/跳跃的亮黄色圆形按钮提示。"""
    if frame is None or frame.ndim != 3 or frame.shape[0] < 530 or frame.shape[1] < 1270:
        return False
    rx, ry, rw, rh = JUMP_PROMPT_ROI
    hsv = cv2.cvtColor(frame[ry : ry + rh, rx : rx + rw], cv2.COLOR_BGR2HSV)
    yel = (hsv[:, :, 0] >= 18) & (hsv[:, :, 0] <= 32) & (hsv[:, :, 1] >= 130) & (hsv[:, :, 2] >= 170)
    ratio = float(np.mean(yel))
    return 0.15 <= ratio <= 0.72
