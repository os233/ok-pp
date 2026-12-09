# 仓库自动化与代码质量配置

[返回文档索引](README.md)

本文记录 `ok-pp` 仓库的三个自动化服务（Dependabot、CodeRabbit、SonarQube Cloud）以及 Sonar CI 覆盖率链路的安装与验收步骤。适用于首次搭建、重装机器人或迁移到新仓库时照抄；订单与档位以各服务官网当前页面为准。

## 1. 组成与前置条件

| 服务 | 作用 | 触发时机 |
| --- | --- | --- |
| Dependabot | 依赖漏洞告警、安全更新、Actions 版本更新 | 定时扫描 / 发现 CVE |
| CodeRabbit | AI 代码审查，生成 PR 摘要与逐行建议 | 打开或更新 PR |
| SonarQube Cloud | 静态分析、质量门禁、覆盖率与重复率 | push 到 `main` / PR / CI |

全部走免费档的前提：

- 仓库保持 **public**，且默认分支上有 OSI 认可的许可证（本项目为 AGPL-3.0）。
- 不启用各服务的付费附加产品（Sonar Advanced Security / Gitar、CodeRabbit 私有仓库方案等）。
- Actions 使用标准 runner；公开仓库的标准 runner 免费，大型 runner 即使公开也计费。

涉及账号的网页操作需要仓库管理员权限。GitHub 在首次安装第三方 App 时可能弹出 sudo mode 二次验证，需账号本人完成。

## 2. Dependabot

### 2.1 网页开启

进入仓库 `Settings → Security and quality → Advanced Security`，确认：

- `Dependabot alerts`：On
- `Dependabot security updates`：On

首次开启 alerts 会要求启用 dependency graph，按确认即可。重新打开该页面复查两个开关都是蓝色 On 才算完成。

### 2.2 版本更新配置

仓库根目录保留 `.github/dependabot.yml`：

```yaml
version: 2
updates:
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "weekly"
```

这里**刻意不配置 `pip` 生态**。AGENTS.md 规定升级 `ok-script` 前必须先走框架同步 Skill，Python 依赖由人工通过 `pip-compile` 维护，避免机器人误升核心运行时。

### 2.3 验收

`Settings → Security and quality → Advanced Security` 页面底部出现 `Dependabot version updates → Edit dependabot.yml`，Actions 页能看到 Dependabot 自己触发的 workflow run。

## 3. CodeRabbit

1. 打开 `https://coderabbit.ai`，用 GitHub 账号登录（OAuth 授权只读组织信息和邮箱）。
2. 组织选择 `os233`，安装范围选「仅指定仓库」，勾选 `ok-pp`。
3. 若 GitHub 弹出 sudo mode，在 GitHub Mobile 或验证器完成确认。
4. 完成后 GitHub `Settings → GitHub Apps → Installed GitHub Apps → coderabbitai → Configure` 应显示 `Selected 1 repository: os233/ok-pp`。

公开仓库自动进入 OSS 档，永久免费且包含 Team 档能力。审查额度按项目热度限制为每小时 1~10 次，个人项目足够。PR 中可用 `@coderabbitai review` 手动触发、`@coderabbitai rate limit` 查余额。

本项目当前**没有 `.coderabbit.yaml`**，使用默认配置。若要减少噪音或指定中文，可自行添加配置文件；字段以 CodeRabbit 官方 Configuration 文档为准。

## 4. SonarQube Cloud（OSS 档 + CI 覆盖率）

### 4.1 先决条件：许可证

OSS 档要求公开的 OSI 许可仓库。确认默认分支（`main`）根目录存在标准许可证全文，本项目为 `LICENSE`（AGPL-3.0）。缺许可证时只能落到基础 Free 档。

### 4.2 创建组织（关键顺序）

**OSS 计划只能在创建组织时选择，已有组织无法原位切换。** 若组织已存在且是 Free 档，只能删除组织后重建（会丢失该项目历史），或联系 SonarSource 支持。

创建步骤：

1. `https://sonarcloud.io` → Log in with GitHub。
2. 欢迎页选择已安装的 GitHub 组织 `os233`（不要选 Manual setup）。
3. 套餐页点击底部的 **Get SonarQube for OSS**，核对 Name/Key 均为 `os233` 后创建。
4. 项目导入页只勾选 `ok-pp`，取消其他预选仓库，点击 Analyze 1 project。
5. 生成的 `sonar.projectKey` 为 `os233_ok-pp`；必须与 `sonar-project.properties` 中的值一致。

删除旧组织：组织 `Administration → Organization settings → Delete Organization`，跳过反馈问卷，输入组织名 `os233` 确认。

### 4.3 关闭 Automatic Analysis

进入 `项目 → Administration → Analysis method`，把 `Automatic analysis` 切到 **Off**。

Automatic Analysis 零配置但**不导入覆盖率报告**，页面会固定显示「Code coverage is not available with Automatic analysis」。只有 CI-based analysis 才能读 `coverage.xml`。两者不能同时开启。

### 4.4 配置 SONAR_TOKEN

1. SonarCloud 右上角头像 → `My Account → Security → Access Tokens`。
2. Token name 填 `github-actions-ok-pp`，Expires in 选 **No expiration**，Generate 后立即复制（页面只显示一次）。
3. GitHub 仓库 `Settings → Secrets and variables → Actions → New repository secret`，Name 填 `SONAR_TOKEN`，Value 粘贴上一步的 token。

**严禁把 token 写入仓库文件、日志或示例。** token 属于账号而非组织，重建组织后无需重新生成。需要轮换时在 SonarCloud 撤销旧 token 并更新 Secret。

### 4.5 仓库侧配置

`.github/workflows/test.yml` 的完整链路：

```yaml
name: Test

on:
  push:
    branches: [dev, main]
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: windows-latest
    env:
      PYTHONIOENCODING: "UTF-8"

    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          python -m pip install -r requirements.txt
          python -m pip install pytest==9.2.0 pytest-cov==7.1.0 ruff==0.17.6

      - name: Ruff check
        run: python -m ruff check src tests

      - name: Pytest with coverage
        run: python -m pytest -q --cov=src --cov-branch --cov-report=xml

      - name: SonarQube Cloud scan
        if: github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository
        uses: SonarSource/sonarqube-scan-action@v8.4.1
        env:
          SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
```

要点：

- `windows-latest`：源码顶层 import `win32gui` / `win32con`，不能用 Ubuntu runner。
- `ruff==0.17.6`：与 `pyproject.toml` 的 `required-version` 一致，版本不符会直接失败。
- `fetch-depth: 0`：Sonar scanner 需要完整提交历史做新代码判定。
- `if:` 条件：跳过 fork PR，避免 secret 缺失导致扫描失败。
- CI 用的工具版本放在 workflow 里，不写进面向运行时的 `requirements.txt`。

`sonar-project.properties` 关键项：

```properties
sonar.projectKey=os233_ok-pp
sonar.organization=os233
sonar.sources=src
sonar.tests=tests
sonar.test.inclusions=tests/**/*.py
sonar.python.version=3.12
sonar.python.coverage.reportPaths=coverage.xml
```

`sonar.exclusions` 把 `ok_templates/`、`assets/` 等模板与图片资产排除，否则扫描报告会被非代码文件淹没。

`pyproject.toml` 中必须有：

```toml
[tool.coverage.run]
relative_files = true
```

否则 coverage.py 在 Windows 上写入绝对路径，Sonar 无法把报告行对应到源码，表现为覆盖率 0。

`.gitignore` 忽略 `.coverage` 和 `coverage.xml`，避免运行期产物被提交。

### 4.6 本地预检

推送 CI 配置前可在本地复现覆盖率步骤：

```powershell
.\.venv\Scripts\python.exe -m pytest -q --cov=src --cov-branch --cov-report=xml
.\.venv\Scripts\python.exe -m ruff check src tests
```

Coverage XML 的 `<source>` 应为 `src`，文件名应是相对路径。

### 4.7 验收

1. push 到 `main` 后，Actions 的 `Test` workflow 应全绿，`Pytest with coverage` 与 `SonarQube Cloud scan` 两步都成功。
2. SonarCloud 项目 Summary 页应显示真实 Coverage 百分比（当前约 35%，21k lines to cover），而不是「not available with Automatic analysis」。
3. Billing 页应显示 `Base plan = SonarQube for OSS`。

coverage.py 本地算出的行覆盖率通常高于 Sonar 显示值：coverage.py 把 `def`、`import` 等行计为可执行，Sonar 不计，两者口径不同，不代表上传失败。

## 5. 本机 Git 操作注意

推送包含 `.github/workflows/` 的改动需要 GitHub token 具备 `workflow` scope。若报：

```text
refusing to allow an OAuth App to create or update workflow ... without `workflow` scope
```

执行：

```powershell
gh auth refresh --hostname github.com --scopes workflow
```

按提示在浏览器完成设备授权后再推送。

提交时按 AGENTS.md 逐文件点名，禁止 `git add -A`：

```bash
git add LICENSE sonar-project.properties .github/dependabot.yml .github/workflows/test.yml
```

## 6. 费用边界

| 场景 | 是否收费 |
| --- | --- |
| 公开仓库 + 标准 Actions runner | 免费 |
| Dependabot（公开或私有仓库） | 免费 |
| CodeRabbit OSS 档（公开仓库） | 免费，无信用卡 |
| SonarQube Cloud OSS 档（公开 OSI 许可仓库） | 免费，公开项目行数与成员不限 |
| 仓库转私有 | Sonar 需 Team（\$34/月起）；CodeRabbit 需付费方案 |
| Sonar Advanced Security / Gitar | 单独订阅，与 OSS 档无关 |
| Actions 大型 runner | 即使公开仓库也计费 |

## 7. 维护清单

- 定期确认 `Dependabot alerts` 与 `security updates` 仍为 On。
- 确认 GitHub Actions Secret `SONAR_TOKEN` 未过期且未被移除。
- 若 Sonar 突然显示覆盖率不可用，检查是否为他人重新打开了 Automatic Analysis。
- 若 `sonar.projectKey` 与 `sonar-project.properties` 不一致，CI 扫描会报 project not found；以 SonarCloud 项目页显示的 Key 为准。
- 组织一旦删除重建，旧分析历史不可恢复；重建后需重新导入项目并复核套餐。
