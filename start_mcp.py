"""开发者 / AI Agent 专用 Headless MCP 服务启动入口。

与用户日常使用的 ``main.py``（关闭 MCP 的 Qt GUI）分离：
- 仅绑定本机 IPv4 loopback，使用随机 Bearer Token 鉴权；
- 自动将当前实例连接信息写入 ``logs/mcp/connections/<pid>-<port>.json``；
- 端口冲突时自动递增探测，支持传入 ``--port <N>`` 或 ``--port 0``。
"""

from __future__ import annotations

import sys

from ok.cli import main as ok_cli_main

from src.core.ok_compat import apply_ok_script_patches


def main(argv: list[str] | None = None) -> int:
    """以 Headless 模式启动 ``ok-pp`` 的 ok-script MCP Server。"""
    apply_ok_script_patches(include_gui=False)
    extra = list(sys.argv[1:] if argv is None else argv)
    return int(ok_cli_main(["mcp", "--config", "src.config:config", *extra]))


if __name__ == "__main__":
    raise SystemExit(main())
