<div align="center">

<img src="docs/banner.jpg" alt="ok-pp：《星布谷地》（Petit Planet）自动化脚本" width="100%">

# ok-pp

<p><b>面向《星布谷地》（Petit Planet）国际服的 Windows 后台自动化脚本。</b></p>
<p>基于 ok-script · 截图识别与模拟键鼠 · 不读内存 / 不改游戏文件 / 不注入进程</p>

**简体中文** · [English](README_en.md)

[![状态-开发中](https://img.shields.io/badge/状态-开发中-F5C842?style=flat-square&labelColor=5B8BA8)](#项目简介)
[![平台-Windows](https://img.shields.io/badge/平台-Windows-BFDDEB?style=flat-square&labelColor=5B8BA8)](#快速开始)
[![Python-3.12](https://img.shields.io/badge/Python-3.12-F6E7B0?style=flat-square&labelColor=5B8BA8)](#快速开始)
[![区服-仅国际服](https://img.shields.io/badge/区服-仅国际服-A8D5BA?style=flat-square&labelColor=5B8BA8)](#项目简介)
[![框架-ok--script](https://img.shields.io/badge/框架-ok--script-E8A0A8?style=flat-square&labelColor=5B8BA8)](https://github.com/ok-oldking/ok-script)
[![协议-AGPL--3.0](https://img.shields.io/badge/协议-AGPL--3.0-D9E8F5?style=flat-square&labelColor=5B8BA8)](#许可证)

[![快速开始](https://img.shields.io/badge/快速开始-Go-F5C842?style=flat-square&labelColor=5B8BA8)](#快速开始)
[![使用手册](https://img.shields.io/badge/使用手册-Go-F5C842?style=flat-square&labelColor=5B8BA8)](#使用手册)
[![功能一览](https://img.shields.io/badge/功能一览-Go-F5C842?style=flat-square&labelColor=5B8BA8)](#已实现功能)
[![反馈问题](https://img.shields.io/badge/反馈问题-Issue-F5C842?style=flat-square&labelColor=5B8BA8)](https://github.com/os233/ok-pp/issues)

</div>

> [!NOTE]
> **首版准备中**：启动、日常领奖、钓鱼、寻路与常驻辅助已有实现，各任务的实机覆盖仍不均。当前适配目标为国际服、简体中文界面与 16:9 窗口；本文提供源码运行说明。

## 项目简介

ok-pp 是面向 HoYoverse《星布谷地》（Petit Planet）**国际服**的 Windows 自动化工具。它基于 ok-script，通过截图识别、OCR 与标准键鼠消息完成启动游戏、日常领奖、钓鱼、寻路、做菜和常驻辅助。

面向国际服客户端，国服独立客户端不在支持范围。模板与 OCR 优先适配简体中文界面，游戏需以 16:9 窗口模式运行；不保证所有区服和显示环境均已实机验证。

程序通过画面识别与标准键鼠接口交互，不读取游戏内存、不修改游戏文件、不注入进程。可在普通桌面运行，也支持通过 Windows `ChildSession` 隔离运行。

## 文档导航

| 你要做什么 | 推荐入口 |
| --- | --- |
| 第一次运行 ok-pp | [快速开始](#快速开始) → [使用手册](#使用手册) |
| 查看当前能做什么 | [已实现功能](#已实现功能) |
| 了解后台运行与 `ChildSession` | [后台识别、前台输入与 ChildSession 指南](docs/background-and-child-session.md) |
| 了解模块分层 | [系统架构设计](docs/architecture.md) |
| 使用 MCP / AI 协作开发 | [AI 自动化与开发闭环指南](docs/ai-automation.md) |
| 从源码开发或新增任务 | [贡献指南](CONTRIBUTING.md) → [AGENTS.md](AGENTS.md) |
| 查找全部指南与历史验收 | [文档索引](docs/README.md) · [阶段记录](docs/records/README.md) |
| 反馈问题 | [提交 Issue](https://github.com/os233/ok-pp/issues) |

## 已实现功能

| 分类 | 已实现内容 | 实机状态 |
| --- | --- | --- |
| 启动与连接 | 自动识别 Google Play / 官方启动器 / 直接启动；绑定窗口、进入游戏与关闭游戏 | Google Play 跨会话启动已有验收；其他渠道待补 |
| 日常与领奖 | 飞件箱、活动签到、足迹手册、万象收藏、街市交游与兑换码；可组合或单独运行 | 已实现，尚缺逐项全量验收 |
| 自动钓鱼 | 定点、海岸巡逻、街市绕桥；鱼影识别、红线防断线、抢鱼回避与渔获台账 | 海岸钓获与三模式特定石礁掉头已有验收；长时与更多场景待补 |
| 生活与寻路 | 青色信标 3D 寻路；自动做菜，含紫/金高品质食材保护 | 寻路与 ChildSession 做菜已有局部验收；更多模式与食材场景待补 |
| 常驻辅助 | 11 项统一触发辅助，可在「快捷辅助」页签集中开关 | 自动对话已验收，其他子项待补 |
| 界面 | 「快捷辅助」页签、「渔获日报 / 累计总览」页签 | 已实现，支持本地统计导出 |
| 开发者工具 | `main_debug.py` 调试入口、`start_mcp.py` 无头 MCP、无头任务命令 | 已实现 |

实机状态来自[阶段验收记录](docs/records/README.md)，只覆盖记录中的具体场景，不能代表所有任务与三种模式均已通过。普通桌面默认后台执行，依赖原始输入的动作按需置前；当前契约见[后台与 ChildSession 架构](docs/background-and-child-session.md)。

常驻辅助分为三组：

- **探索与互动**：自动对话、自动拾取、自动跳跃、自动吃食物。
- **采集与小游戏**：自动提竿、自动赶海、自动捕虫、自动节奏挑战、辅助做菜。
- **界面自动领奖**：足迹手册自动领取、万象收藏自动领取。

触发任务默认关闭，请在「快捷辅助」页签或任务页按需开启。旧版 `AutoDialogTask` 只处理剧情右上角「跳过」按钮，不能替代常驻辅助中的自动对话。

## 快速开始

> [!IMPORTANT]
> 游戏或启动器以管理员身份运行时，ok-pp 也需以管理员权限启动，否则可能无法向其窗口发送输入。以下命令在仓库根目录的 PowerShell 中执行；已有 `.venv` 时直接使用，不必重新创建。

1. 准备 Windows 10/11 x64、Python 3.12。游戏使用国际服客户端，窗口模式、16:9 比例（最低 1280×720，推荐 1920×1080）、界面语言简体中文。
2. 克隆仓库并安装依赖：

   ```powershell
   git clone https://github.com/os233/ok-pp.git
   cd ok-pp
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. 启动 GUI：

   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```

4. 打开「快捷辅助」，先看顶部的运行模式和连接状态。普通桌面保持默认设置即可。要隔离宿主键鼠，先在 Child Session 页连接子会话，再选择 `ChildSession` 捕获。
5. 在「任务」页选择任务并开始。游戏未绑定时会先尝试连接或启动。若自动识别选错渠道，在「启动方式」中手动选择 Google Play 或官方启动器。已有游戏窗口请保持非最小化。

## 使用手册

### 运行入口

| 入口 | 用途 |
| --- | --- |
| `main.py` | 终端用户 GUI，MCP 默认关闭 |
| `main_debug.py` | 调试 GUI，输出详细日志 |
| `start_mcp.py` | 开发者 / AI Agent 无头 MCP 服务 |
| `python -m ok run_task <Task> --config src.config:config` | 无头运行单个任务，兼容 `ok-manager` 队列 |

### 任务与页签

1. 在「任务」页选择需要的任务。游戏未绑定时会自动执行启动与绑定；已绑定时直接运行所选任务。新启动游戏后的自动进游由「启动后自动进入游戏」设置控制。
2. 「快捷辅助」显示待命、等待启动、排队中、运行中和已暂停。等待或排队时可以取消，运行中可以停止。常驻辅助需要勾选子项、打开总开关并启动执行器。关闭总开关会保留勾选。
3. 在「渔获日报」页签查看当日渔获、累计统计与鱼种排行，可导出 JSON；台账仅保存在本机。
4. 若修改过游戏内快捷键，请在全局设置「游戏按键」中同步修改；改过键位而不更新配置会导致任务按键无效。

常用任务类名：`LauncherTask`、`DailyTask`、`FishingTask`、`CoastalFishingTask`、`BazaarBridgeFishingTask`、`AutoCookTask`、`AutoNavigateTask`、`CloseGameTask`。

```powershell
.\.venv\Scripts\python.exe -m ok run_task DailyTask --config src.config:config
```

框架参数 `-e` 会在单次任务正常完成后尝试**关闭游戏和应用**。只想运行一次任务时，按上例省略它。单独运行「关闭游戏」不会先启动游戏。新配置默认仅正常关闭，旧版保存的超时强退仍会生效，强退可能中断保存。宿主控制子会话时只发送正常关闭请求。

### 后台模式

| 使用场景 | 选择方式 | 键鼠和焦点 |
| --- | --- | --- |
| 普通桌面 | 默认 WGC，失败时回退 BitBlt | 可遮挡游戏。界面点击可能短暂借用光标，部分快捷键、移动和转视角会临时置前。自动寻路全程使用前台 |
| 宿主控制子会话 | 在支持的 Windows 版本连接 Child Session，选择 `ChildSession` 捕获 | 子会话代理负责截图与输入。断连时先重连，宿主不代发输入 |
| 子会话内运行 | 由 `ok-manager` 等在子会话中直接启动脚本 | 在该会话内使用 WGC 和 Pynput，自动禁用嵌套会话 |

「已连接」表示已绑定设备和窗口。画面能否刷新、游戏是否接受输入，需要看实际画面变化。切换模式前先停止当前任务，避免长按途中更换设备。

### 常见问题

- **识别不到游戏窗口**：确认游戏已启动、以 16:9 窗口模式运行且未最小化；管理员权限需与游戏一致。
- **后台按键无效果**：部分 Unity 快捷键没有可靠的后台窗口消息路径，会由 `PPInteraction` 自动置前执行；需要完全隔离宿主焦点时请使用 `ChildSession`。
- **画面识别异常**：建议使用默认亮度与游戏内滤镜，关闭帧率叠加层，并确认界面语言为简体中文。
- **游戏路径**：由 `src/core/game_locator.py` 自动发现，不需要在 README 或配置中填写本机路径。

### 界面外观

在「设置」中选择浅色、深色或跟随系统；强调色与窗口背景由框架和 Windows 环境提供。项目保留现有横幅与界面风格，不需要修改框架代码即可调整主题。

### 开发校验

```powershell
.\.venv\Scripts\python.exe scripts\check.py
```

该命令依次执行 Ruff、全量 pytest、字节码编译与空白检查。也可按 [AGENTS.md](AGENTS.md) 中的标准命令逐项运行。

开发环境准备、依赖约束及提交规范见[贡献指南](CONTRIBUTING.md)。

## 计划中功能

功能范围参考 [MaaPetit](https://github.com/architect9331/MaaPetit)，实现基于 ok-script。以下方向尚未完成，顺序会按实机反馈调整：

| 方向 | 计划内容 |
| --- | --- |
| 生活工作台 | 农作物堆肥、花朵杂交、料理食谱离线查询 |
| 钓鱼扩展 | 更多岸线与鱼种、长时间巡逻稳定性回归 |
| 后台交互 | 扩大可后台执行的游戏动作范围，减少普通桌面模式必须置前的场景 |
| 适配与本地化 | 英文 / 繁体中文界面，更多国际服显示环境 |
| 发行与文档 | 稳定版安装包、自动更新与独立文档站 |

## Bug 反馈

请通过 [GitHub Issues](https://github.com/os233/ok-pp/issues) 提交 Bug 或建议，并尽量包含：

- 问题现象与复现步骤；
- ok-pp 版本或提交号、Windows 版本、区服、分辨率与游戏语言；
- 运行模式（`ChildSession` / 普通桌面后台 / 子会话内部）与捕获方式；
- 相关日志或截图，必要说明期望行为与实际行为。

提交前请遮住账号、UID、本机绝对路径与令牌等敏感信息。`configs/`、`logs/`、`screenshots/`、`user_data/` 是运行期目录，不必提交。

## 免责声明

> [!CAUTION]
> 本项目开源免费，仅供学习与交流。程序通过画面和键鼠与游戏交互，但任何第三方自动化工具都存在账号风险，请自行判断并承担后果。

> [!WARNING]
> 《星布谷地》、Petit Planet 是 HoYoverse 的商标。本项目为个人作品，与 HoYoverse 无任何关联。

## 致谢

- [ok-script](https://github.com/ok-oldking/ok-script) —— 截图、识别、输入与任务调度框架。
- [OnnxOCR](https://github.com/ok-oldking/OnnxOCR) —— 中文 OCR，基于 OpenVINO。
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) —— 界面组件。
- [PyAppify](https://github.com/ok-oldking/pyappify) —— 打包与更新。
- [MaaPetit](https://github.com/architect9331/MaaPetit) 提供了抛竿后观察状态变化的思路。
- [better-petit-planet](https://github.com/Sonder9999/better-petit-planet) 提供了根据提示消失与重现控制连续拾取的思路。
- [XXB 项目说明](https://github.com/mywen35-beep/XXB) 用于对照钓鱼场景与统计功能。[ok-ef](https://github.com/AliceJump/ok-end-field) 用于参考启动器与任务分层。
- [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) / [ok-nte](https://github.com/BnanZ0/ok-nte) —— 使用文档写法参考。

## 许可证

本项目源代码采用 [AGPL-3.0-only](LICENSE)。第三方依赖及素材按各自许可证执行。

---

<div align="center">

一颗小星球，一段自己的日常。<br>
<sub>欢迎提交附带复现步骤与脱敏截图的问题反馈。</sub>

</div>
