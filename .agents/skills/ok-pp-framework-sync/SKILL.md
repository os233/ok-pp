---
name: ok-pp-framework-sync
description: 持续跟进与升级 ok-script 框架版本时使用。用于检查上游更新、比对 ChildSession/MCP/设备层/模板 API 差异、更新依赖锁文件并完成回归验证。
---

# ok-script 框架持续跟进 SOP

当需要检查或升级 `ok-pp` 所依赖的 `ok-script` 版本时，按以下顺序执行，确保不引入破坏性回归。

## 1. 检查当前锁定版本与上游变化

```powershell
# 查看当前虚拟环境安装的 ok-script 版本与内置技能
.\.venv\Scripts\python.exe -c "import importlib.metadata as m; print(m.version('ok-script'))"
.\.venv\Scripts\python.exe -c "from ok.core.skills import list_skills; print([s['id'] for s in list_skills()])"
```

若本地存在上游参考源码仓（如 `<本地 ok-script 参考仓目录>`），通过 `git log` 重点审查以下模块的提交记录：

- `ok/child_session/` 与 `ok/device/DeviceManager.py`（ChildSession 宿主模式、子会话内防嵌套 `in_child_session` 逻辑、`ChildSessionInteraction` / `ChildSessionWindow` 签名）
- `ok/device/interaction_methods/`（`PostMessageInteraction`、`PynputInteraction`、`keys.py` 是否有基类签名或字段变更）
- `ok/core/mcp_server.py` 与 `ok/cli.py`（MCP 工具清单、连接文件格式、CLI 参数）
- `ok/feature/FeatureSet.py` 与 `ok/core/template_store.py`（Split 模板导出与加载规则）
- `ok/core/start_controller.py`（`calculate_pc_exe_path`、`launch_arguments`、`start_method` 钩子签名）

## 2. 兼容性影响核对

逐项检查 `ok-pp` 中对接框架的边界文件：

1. `src/config.py`：核对 `windows`、`child_session`、`template_matching`、`gui`、`ocr`、`onetime_tasks`、`trigger_tasks` 字段是否对齐新版本默认契约。
2. `src/interaction/pp_interaction.py`：确认 `PostMessageInteraction` 基类接口（`click`/`swipe`/`scroll`/`send_key`/`on_destroy`/`should_capture`）无签名破坏。
3. `src/tasks/BasePPTask.py`：确认三模式适配层（`ChildSessionInteraction` / `PynputInteraction` / `PPInteraction`）与新版本方法名一致。
4. `start_mcp.py` / `main.py` / `main_debug.py`：确认启动入口与 `ok.cli` 行为一致。

## 3. 升级与锁定依赖

1. 更新 `requirements.in` 中的版本约束（必要时同步 `pyproject.toml`）。
2. 使用 `uv pip compile` 重新生成锁定的 `requirements.txt`（避免手工零散改动），并在 `.venv` 中安装验证：

```powershell
uv pip compile requirements.in -o requirements.txt --python-version 3.12
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
```

3. 升级完成后核查 `.agents/skills/ok-script-develop/SKILL.md` 是否仍能正常发现新版本自带的全部 Consumer Skills。

## 4. 全量回归验收

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check src tests
```

- 确认所有离线单元测试全部通过且无新增严重弃用警告。
- 若涉及 `ChildSession`、`DeviceManager` 或 `PPInteraction` 接口变动，必须补齐对应单元测试并在条件允许时做一次 Headless MCP 冒烟验证。
- 同步更新 `docs/architecture.md` 或 `docs/background-and-child-session.md` 中发生变化的架构契约（只写终态设计，不写流水账）。
