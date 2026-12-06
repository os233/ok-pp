"""配置自检：任务登记的模块和类都能导入，窗口与交互层配置无误。"""

import importlib
import json
import os

from src.config import GAME_EXE, GAME_HWND_CLASS, config
from src.interaction import PPInteraction


def test_every_registered_task_is_importable():
    for module_name, class_name in config["onetime_tasks"] + config["trigger_tasks"]:
        module = importlib.import_module(module_name)
        assert hasattr(module, class_name), f"{module_name} 里没有 {class_name}"


def test_game_window_targets_petit_planet():
    win = config["windows"]
    assert win["exe"] == [GAME_EXE]
    assert win["hwnd_class"] == GAME_HWND_CLASS
    assert win["interaction"][0] is PPInteraction
    assert win["capture_method"][0] == "WGC"
    assert config["supported_resolution"]["ratio"] == "16:9"


def test_paths_exist():
    assert os.path.isfile(config["gui_icon"])
    with open(config["template_matching"]["coco_feature_json"], encoding="utf-8") as f:
        coco = json.load(f)
    assert {"images", "annotations", "categories"} <= coco.keys()
