"""调试入口：打开 debug 模式，日志更详细，模板会按 coco 标注自动裁剪。"""

import ok

from src.config import config
from src.core.ok_compat import apply_ok_script_patches

if __name__ == "__main__":
    apply_ok_script_patches(include_gui=True)
    config["debug"] = True
    ok.OK(config).start()
