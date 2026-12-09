# 全仓 Ruff 清理与回归验收（2026-12-09）

## 验收结果

| 检查 | 修改前 | 修改后 |
| --- | --- | --- |
| `ruff check . --no-cache` | 343 项告警，44 个文件，退出码 1 | `All checks passed!`，退出码 0 |
| 全量 pytest | 295 passed，2 warnings | 306 passed，2 warnings |
| compileall | 本次基线未执行 | 退出码 0 |
| `git diff --check` | 本次基线未执行 | 退出码 0 |

检查使用项目 `.venv`、Python 3.12 与 Ruff 0.17.6。两条 pytest 告警来自已安装 ok-script 的 Qt 高 DPI 弃用 API；本次未修改第三方包。

## 修复范围与兼容边界

- 保留现行 Ruff 规则，在 `pyproject.toml` 增加 `required-version = "==0.17.6"`，防止不同 Ruff 版本使用不同规则默认值或诊断行为。依赖清单与锁文件保持原样。
- 原有 12 项 `N999` 使用逐文件的配置豁免，原因是任务模块路径已用于任务注册、配置和外部导入。未重命名模块，未为整个任务目录关闭命名检查，未新增其他规则豁免。
- 清理未使用导入、导入排序、旧类型导入、未使用的解包变量及无 `ndigits` 的 `round()` 外层冗余 `int()`。条件合并保持原有短路求值顺序；仅对审查过的规则应用定点修复，没有全仓应用不安全自动修复。
- 海岸掉头与街市重试回调移至所属循环外，继续通过闭包读取最新里程、岸线方向、画面和过滤列表，避免循环绑定告警与冻结当轮状态。节奏视觉模板表明确标为 `ClassVar`，保持既有类共享语义。
- 文件读取仅对 I/O、解码和 JSON 格式错误回退；统计落盘仅对 I/O 错误回退。内部参数、键位配置、OCR 与取消异常向上传递。
- Windows/COM、OpenVINO 与 OpenCV 调用按实际异常类型保留回退；原生回调无法跨 ABI 抛错，保留异常日志与既有停止通知。资源清理保留必要的尽力恢复；输入适配器尝试释放其余按键后重新抛出首个释放错误。

本次开始时已有钓鱼转向、启动器、Google Play 会话及相关测试和验收文档的未提交改动。保留这些业务变更，只在相应文件叠加本次相关修复。历史验收报告中的 Ruff 基线不改写。

## 一条命令复现

在仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe scripts\check.py
```

`scripts/check.py` 自行定位仓库根目录与仓库虚拟环境，因此也可从其他工作目录传入脚本路径调用。检查顺序为 Ruff 版本、全仓无缓存 Ruff、全量 pytest、compileall 和 Git 空白检查；首个失败返回其退出码，后续步骤不执行。

采用 Python 入口以兼容受限的 PowerShell 脚本执行环境。实际通过 Windows PowerShell 5.1 启动，完整入口退出码为 0：

```powershell
powershell.exe -NoProfile -Command '.\.venv\Scripts\python.exe scripts\check.py; exit $LASTEXITCODE'
```

如需逐项运行，等价命令为：

```powershell
.\.venv\Scripts\python.exe -m ruff --version
.\.venv\Scripts\python.exe -m ruff check . --no-cache
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m compileall -q src tests scripts start_mcp.py main.py main_debug.py
git diff --check
```

复跑环境须已按项目环境规范准备 Python 3.12、项目依赖、pytest 与 Ruff 0.17.6；检查入口不安装包、不自动修复代码。

## 回归证据

`tests/test_error_boundaries.py` 新增 11 个用例，使用 mock 和临时目录，覆盖：

- 损坏 JSON、非法编码与文件读取权限失败的安全回退，默认容器不会在调用之间共享。
- JSON 内部编程错误、统计参数错误、键位配置错误与 OCR 参数错误向调用方暴露。
- 可选抓帧仍传播任务取消信号。
- 单个按键释放失败后继续释放鼠标及其余输入，并重新抛出失败。
- 计划任务 COM 失败可以回退，内部调用错误仍抛出。
- OpenVINO 模型加载失败回退 OpenCV，内部 API 错误不伪装为后端不可用。

最初 8 个用例在修复业务代码前实际运行：`6 failed, 2 passed`，六处失败均为预期异常被吞掉。修复后这 8 个用例通过，随后增加的 3 个外部边界用例也通过。异常边界、自启守护和石礁转向专项回归为 `114 passed`；最终完整回归为 `306 passed, 2 warnings`。

另外实际验证了检查入口的失败行为：

1. 在 `scripts/` 临时创建引用未定义变量的探针文件，从仓库外启动入口；检测到 `F821`，入口退出码为 1，未启动 pytest。探针通过 `finally` 删除，随后 `ruff check . --no-cache` 再次通过。
2. 用命令行临时覆盖 `required-version` 为不兼容版本；Ruff 退出码为 2，拒绝执行检查。没有修改项目配置或安装的 Ruff 版本。

本次未操作真实键鼠、游戏、ChildSession 或 GUI。测试与静态检查通过不代表三模式游戏实机行为均已重新验收；异常收窄涉及的 Windows/COM 原生失败路径仍需实际运行时观察。
