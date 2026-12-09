"""使用仓库虚拟环境执行完整质量检查，首个失败决定进程退出码。"""

from __future__ import annotations

import subprocess
from pathlib import Path


def main() -> int:
    """从仓库根目录检查所有受版本控制的代码及未忽略的新文件。"""
    root = Path(__file__).resolve().parents[1]
    python = str(root / ".venv" / "Scripts" / "python.exe")
    checks = (
        ("Ruff version", (python, "-m", "ruff", "--version")),
        ("Ruff", (python, "-m", "ruff", "check", ".", "--no-cache")),
        ("pytest", (python, "-m", "pytest", "-q", "-p", "no:cacheprovider")),
        ("compileall", (
            python, "-m", "compileall", "-q", "src", "tests", "scripts", "start_mcp.py", "main.py", "main_debug.py",
        )),
        ("git diff --check", ("git", "diff", "--check")),
    )
    for label, command in checks:
        print(f"== {label} ==", flush=True)
        result = subprocess.run(command, cwd=root, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
