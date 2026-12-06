---
name: ok-script-develop
description: 动态发现并使用本项目当前安装版本 ok-script 自带的官方 Consumer Skills（develop、generate-templates、reload-tasks、write-test、setup-env、setup-project、use_venv），确保开发流程与框架版本保持同步。
---

# 使用已安装的 ok-script 官方 Skills

本 Skill 仅负责定位当前项目虚拟环境中实际安装的 `ok-script` Consumer Skills，不复制粘贴框架文档正文，以便随 `ok-script` 升级自动同步最新规范。

## 1. 定位官方 Skill 目录

在 `ok-pp` 仓库根目录使用项目虚拟环境查询已安装的官方 Skills（无需启动 GUI 或 MCP）：

```powershell
.\.venv\Scripts\python.exe -c "from ok.core.skills import list_skills; import json; print(json.dumps(list_skills(), ensure_ascii=False, indent=2))"
```

若本机存在本地 `ok` 源码链接，也可优先检查 `<resolved-ok>/../.agents/skills`，否则使用上方输出返回的 `agent_resources/.agents/skills` 绝对路径。

## 2. 按需读取官方 Skill

根据当前工作类型读取对应 `SKILL.md`（并按其原始路径解析相对链接，如 `docs/mcp.md`、`references/windows-input.md`）：

| 工作内容 | 官方 Skill ID |
| --- | --- |
| 创建或修复 `.venv`、安装可选依赖 | `setup-env` |
| 配置项目入口、GUI/MCP 启动器 | `setup-project` |
| 使用 `ok-script` API / MCP 开发与调试任务 | `develop` |
| 原地修改已注册任务并经 MCP 热重载 | `reload-tasks` |
| 制作 `ok_templates/` 标注并导出 `assets/templates/` Split 资产 | `generate-templates` |
| 使用 `TaskTestCase` 与截图夹具编写回归测试 | `write-test` |
| 选择正确的 Python 解释器 | `use_venv` |

## 3. 与 `ok-pp` 项目规范叠加

阅读完官方 Skill 后，必须同时遵守本项目根目录 `AGENTS.md` 与 `.agents/skills/ok-pp-task-dev/SKILL.md` 的特有约束：

- 业务任务必须继承 `src.tasks.BasePPTask.BasePPTask`，严禁绕过 `interaction` 直接调用宿主机 Win32 API。
- 同时保证 **ChildSession 宿主模式**、**ChildSession 内部运行模式** 与 **非 ChildSession 无感后台模式** 全部可用。
- 游戏内抓图与交互走 `ok-script` MCP；外部桌面窗口验证或启动器交互按需走 `ok-use`。
