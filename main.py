import ok

from src.config import config
from src.core.ok_compat import apply_ok_script_patches

if __name__ == "__main__":
    apply_ok_script_patches(include_gui=True)
    ok.OK(config).start()
