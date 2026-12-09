# Ruff 开发规范

## 配置与适用范围

仓库根目录的 `pyproject.toml` 是 Ruff 规范的唯一配置入口：

- 使用项目 `.venv` 中的 Ruff 0.17.6，由 `required-version` 强制校验版本。
- 目标 Python 版本为 3.12，关闭 preview 规则。
- `lint.select` 按规则族列出 407 个具体规则编号，明确检查范围；`ignore = []`，不做全局规则豁免。
- 12 个既有任务模块仅定点豁免 `N999`。这些路径用于任务注册、配置与外部导入，保留原名以维持兼容。新模块继续接受命名检查。
- `ruff check .` 遵循 Ruff 文件发现规则、默认排除项和 `.gitignore`，覆盖未忽略的新文件。运行期目录与虚拟环境保持排除。

本次显式化与 Ruff 0.17.6 的原有默认规则集合完全一致，启用规则和允许修复的规则集合均无新增或删除。使用具体编号是为了让后续版本新增规则进入显式审查流程；直接选择整个规则族会扩大当前范围。

`line-length = 120` 是项目行宽设置，新增和修改代码应遵守。目前未启用 `E501`，统一检查入口也不运行 `ruff format --check`；因此当前 lint 通过不等于所有历史代码都符合严格行长或统一排版。严格行长与全仓格式化需要单独评估、验收。

## 开发时怎样处理告警

| 常见规则 | 应遵守的边界 |
| --- | --- |
| `F401`、`F821`、`I001` | 清理未使用导入，修复未定义符号，保持导入顺序。 |
| `B023` | 明确回调需要绑定当轮值还是共享后续更新的状态，避免机械冻结变量。 |
| `BLE001`、`S110`、`S112` | 外部边界按实际异常类型处理；内部错误和取消信号应向上传递；必要清理不能静默吞错。 |
| `RUF012` | 明确可变数据由实例独享还是由类共享，分别采用实例初始化或 `ClassVar` 声明。 |
| `SIM`、`UP` 中列出的规则 | 简化时保留短路顺序、返回值类型与任务生命周期语义。 |
| `RUF100` | 删除已失效的行级 `noqa`，防止历史豁免继续掩盖问题。 |

排查单项告警时，先查看规则解释及对应调用边界：

```powershell
.\.venv\Scripts\python.exe -m ruff rule B023
.\.venv\Scripts\python.exe -m ruff check src/tasks/_coastal_fishing_engine.py --no-cache
```

自动修复只在审查过的文件范围内使用，例如 `ruff check <文件> --fix`，修复后复核差异并运行相关测试。不在统一检查入口执行自动修复，也不全仓执行 `--unsafe-fixes`。

新增豁免必须限定到具体规则和最小必要范围，并在代码附近或配置中说明兼容原因。不能用关闭整个规则族或排除业务目录来维持零告警。

## 统一回归入口

```powershell
.\.venv\Scripts\python.exe scripts\check.py
```

入口依次检查 Ruff 版本、全仓无缓存 Ruff、全量 pytest、compileall 与 `git diff --check`，任一步失败即返回其退出码，适用于本地提交前自检。

仓库 CI（`.github/workflows/test.yml`）在 `dev` / `main` 推送与 Pull Request 时于 `windows-latest` 上执行 `ruff check src tests` 与全量 pytest，Ruff 版本与本地 `required-version` 保持一致。

## 修改规则与升级版本

1. 明确规则变更要拦截的实际问题，读取 `ruff rule <编号>`，评估现有代码和框架兼容性。
2. 修改 `lint.select` 中的具体编号；升级 Ruff 时同步修改 `required-version`，检查规则的移除、重命名和行为变化。依赖和锁文件变更仍遵循项目确认约束。
3. 对比修改前后的有效规则集合，解释每项新增和删除。不能只比较告警数量，因为规则减少也可能得到零告警。
4. 运行受影响测试与统一回归入口；涉及业务行为时补充行为回归，避免为配置字面量编写重复的源码扫描测试。

当前等价性可以用下面的只读命令复现。它通过 Ruff 实际解析后的设置比较显式配置与同版本原默认值；若后续有意调整项目规则，此比较应作为差异报告使用：

```powershell
@'
import re
import subprocess
import sys

def rules(extra):
    command = [sys.executable, "-m", "ruff", "check", "src/config.py", "--show-settings", *extra]
    text = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    result = {}
    for field in ("enabled", "should_fix"):
        section = text.split(f"linter.rules.{field} = [", 1)[1].split("]", 1)[0]
        result[field] = set(re.findall(r"\(([A-Z]+\d+)\)", section))
    return result

current = rules([])
baseline = rules(["--isolated", "--config", 'target-version="py312"'])
for field in current:
    added = sorted(current[field] - baseline[field])
    removed = sorted(baseline[field] - current[field])
    print(f"{field}: {len(current[field])}; added={added}; removed={removed}")
    assert not added and not removed
'@ | .\.venv\Scripts\python.exe -
```

## 规则显式化验收记录

2026-12-09，以显式化前的实际设置和同版本隔离默认值分别核对：启用规则 407 → 407，允许修复规则集合 407 → 407，新增 0、删除 0；12 个文件级命名例外保持一致。完整质量检查通过：全仓 Ruff 零告警，pytest 306 passed、2 个既有上游 Qt 弃用告警，compileall 与 Git 空白检查退出码为 0。

本次仅修改 Ruff 配置与本规范文档，未修改业务代码或执行游戏实机操作。此前告警清理的行为回归证据见 [全仓 Ruff 清理与回归验收](records/ruff-cleanup-2026-12-09.md)。
