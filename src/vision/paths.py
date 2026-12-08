"""视觉素材、ONNX 模型与静态数据路径解析。

与 ``assets/templates/``（仅用于 ok-script Split 命名特征导出）分离存放，
确保 ``FeatureSet`` 不会校验无关文件。
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ASSETS_ROOT = PROJECT_ROOT / "assets"
VISION_ROOT = ASSETS_ROOT / "vision"
MODELS_ROOT = ASSETS_ROOT / "models"
DATA_ROOT = ASSETS_ROOT / "data"


def vision_path(*parts: str) -> Path:
    """定位 ``assets/vision`` 下的专用 720p 视觉模板路径。"""
    return VISION_ROOT.joinpath(*parts)


def model_path(*parts: str) -> Path:
    """定位 ``assets/models`` 下的 ONNX 模型路径。"""
    return MODELS_ROOT.joinpath(*parts)


def data_path(*parts: str) -> Path:
    """定位 ``assets/data`` 下的静态数据路径（如拱桥图集、内置兑换码）。"""
    return DATA_ROOT.joinpath(*parts)
