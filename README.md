<div align="center">

<img src="docs/banner.jpg" alt="ok-pp：《星布谷地》（Petit Planet）自动化脚本" width="100%">

# ok-pp — 《星布谷地》(Petit Planet / PP) 国际服 Windows 后台自动化脚本

**简体中文** · [English](README_en.md)

<img src="https://img.shields.io/badge/状态-骨架-F5C842?style=flat-square&labelColor=5B8BA8" alt="状态：骨架">
<img src="https://img.shields.io/badge/平台-Windows-BFDDEB?style=flat-square&labelColor=5B8BA8" alt="平台：Windows">
<img src="https://img.shields.io/badge/Python-3.12-F6E7B0?style=flat-square&labelColor=5B8BA8" alt="Python 3.12">
<img src="https://img.shields.io/badge/框架-ok--script-E8A0A8?style=flat-square&labelColor=5B8BA8" alt="框架：ok-script">
<img src="https://img.shields.io/badge/区服-国际服-A8D5BA?style=flat-square&labelColor=5B8BA8" alt="区服：国际服">

</div>

**ok-pp** 是面向 HoYoverse《星布谷地》（Petit Planet，简称 PP）国际服的 Windows 桌面自动化脚本与日常辅助工具，基于 ok-script 与 OnnxOCR（OpenVINO）构建。通过纯截图识别与模拟键鼠完成启动游戏、自动跳过对话与后续一键日常、钓鱼等重复操作，支持 Windows 无感后台与 ChildSession 隔离运行，不读内存、不改游戏文件、不注入进程。

> [!NOTE]
> **当前进度（骨架阶段）**：`ok-script` 主程序与三模式后台交互层已跑通，任务列表已接入「启动游戏」「一键日常」和「自动对话」；但游戏界面模板尚未采集，目前「一键日常」各步骤会记作跳过，「启动游戏」与「自动对话」仍待实机完整校准。

<!-- TODO: 后续补充主界面 GUI 或后台运行实拍截图：![ok-pp 主界面演示](docs/screenshot-main.png) -->

## 这是什么

国际版《星布谷地》（Petit Planet）使用 HoYoverse 通行证，包含 America、Asia、Europe、TW/HK/MO 四个区服。作者日常游玩亚服，模板与 OCR 优先按**简体中文界面（16:9 窗口模式）**制作，其他国际服区服使用简体中文界面同样兼容；国服「露卡之心」为独立客户端，本项目不作支持。

### 当前已落地能力

- **三模式后台交互与截图**：支持 Windows `ChildSession` 隔离后台（兼容 `ok-manager`）及普通桌面 `WGC` + `PPInteraction` 无感后台，已完成 `PetitPlanet.exe` 实机交互验证。
- **多渠道自动启动（待完整验证）**：自动识别 Google Play Games on PC、官方启动器（`HYP.exe`）与直接启动，支持启动器后台 OCR 识别与零抢焦点击。
- **自动对话原型（默认关闭）**：基于 OCR 检测右上角「跳过」按钮，待 1920×1080 实机坐标校准。
- **一键日常框架（待采集模板）**：已实现飞件箱、活动签到、络米足迹、万象收藏、星空街市交游、兑换码 6 步调度与去重逻辑，模板到位后即可启用。
- **开发者与 AI 协作支持**：内置 `main_debug.py` 调试入口与 `start_mcp.py` Headless MCP 服务。

## 功能

| 分类 | 内容 | 进度 |
| --- | --- | --- |
| 日常 | 飞件箱、活动签到、络米足迹、万象收藏、星空街市交游、兑换码 | 任务框架已有，等模板 |
| 启动 | 启动游戏：自动识别 Google Play / 官方启动器渠道并拉起客户端 | 已写，未完整实机验证 |
| 常驻辅助 | 自动对话 | 已写，未校准，默认关 |
| 常驻辅助 | 拾取、提竿、进食、跳跃、赶海、捕虫、做菜 | 计划中 |
| 钓鱼 | 海岸巡逻、街市桥区、定点钓鱼 | 计划中 |
| 寻路 | 信标导航、去星空街市或友邻身边 | 计划中 |
| 工作台 | 农作物堆肥、花朵杂交、料理食谱（离线查询） | 计划中 |
| 其他 | 定时任务、快捷键 | ok-script 自带 |

功能范围照着 [MaaPetit](https://github.com/architect9331/MaaPetit) 列的，实现换成 ok-script。

## 设计目标

- **能看就不猜** —— 只认屏幕上看得到的东西，认不出就停下来报错，不瞎点。
- **能后台就后台** —— 游戏和 ok-script 允许的话，任务跑着不抢你的鼠标。
- **能中文就中文** —— 模板、OCR、任务名、配置项都先做简体中文，英文以后补。
- **能点就不敲** —— 用 ok-script 自带的 Qt 界面勾任务，不用开命令行。

## 外观

ok-script 目前没有项目级的主题或配色配置，界面外观由用户在 GUI 里自己调：

- **明暗主题**：「设置」里可选浅色、深色或跟随系统。
- **强调色**：跟随 Windows「个性化 → 颜色 → 强调色」。想贴近横幅的雾蓝，可以在系统里把强调色设成 `#5B8BA8` 一类的颜色；浅色主题下 ok-script 会自动加深强调色，保证按钮文字可读。
- **窗口背景**：只有 Windows 11 的「设置」里会出现背景材质选项（云母 / 亚克力 / 无），Windows 10 固定为纯色。

项目不会为了换肤去改 ok-script 的界面代码。

## 快速开始

> [!TIP]
> 游戏开窗口模式，1920×1080（或其他 16:9 分辨率），语言选简体中文。

```powershell
git clone https://github.com/os233/ok-pp.git
cd ok-pp
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe main.py
```

不用 uv 的话，`py -3.12 -m venv .venv` 然后 `.venv\Scripts\python.exe -m pip install -r requirements.txt`，效果一样。

> [!IMPORTANT]
> 游戏和启动器（`HYP.exe`）如果以管理员身份运行，ok-pp 也要以管理员身份启动，否则点不进窗口。Google Play Games on PC 渠道账号会被自动识别，并在全局「启动方式」下经由 `googleplaygames://` 协议与星布谷地启动器自动完成拉起与点击「开始游戏」。

## 目录结构

```text
ok-pp/
├── AGENTS.md                # AI Coding 强制约束与 Skills / 文档路由总纲
├── main.py                  # 终端用户 Qt GUI 入口（关闭 MCP）
├── main_debug.py            # 调试入口，日志更详细
├── start_mcp.py             # 开发者 / AI Agent 专用 Headless MCP 入口
├── .agents/skills/          # 项目级 Skills（含 ok-script 官方技能动态发现）
├── src/
│   ├── config.py            # ok-script 配置：进程名、ChildSession、截图、交互层、OCR、任务列表
│   ├── globals.py           # 全局单例（食谱表、花朵配方以后放这）
│   ├── core/
│   │   └── game_locator.py  # 游戏客户端、启动器与发行渠道动态自动发现（零硬编码路径）
│   ├── interaction/
│   │   ├── pp_interaction.py# PPInteraction：非 ChildSession 后台无感 UI 交互 + 双通道键盘
│   │   ├── mouse_blocker.py # WH_MOUSE_LL 低级鼠标守卫（租约保护 + 物理位移累积回放）
│   │   └── window.py        # 窗口枚举、用户活动礼让、工作区安全边界、DPI 坐标与 SendInput 封装
│   └── tasks/
│       ├── BasePPTask.py    # 统一任务基类（三模式后台路由、暂停感知 loop、游戏按键）
│       ├── LauncherTask.py  # 自动识别 Google Play / 官方启动器并后台点击开始游戏
│       ├── DailyTask.py     # 一键日常
│       └── AutoDialogTask.py# 自动对话（触发任务）
├── ok_templates/            # 原始 16:9 完整截图与源 COCO 标注
├── assets/
│   ├── templates/           # Split 拆分导出的运行期模板 PNG
│   └── coco_annotations.json# 向后兼容的 COCO 元数据
├── docs/                    # 架构设计、完全后台与 ChildSession、AI 自动化文档
├── icons/icon.png
├── tests/                   # pytest 单元测试
├── requirements.in          # 直接依赖
├── requirements.txt         # 锁定版本
├── pyappify.yml             # PyAppify 打包配置
└── pyproject.toml
```

`configs/`、`logs/`、`screenshots/` 是运行时生成的，已经在 `.gitignore` 里。

## 开发

```powershell
.venv\Scripts\python.exe main_debug.py     # 调试模式 GUI 启动
.venv\Scripts\python.exe start_mcp.py      # 开发者 / AI Agent Headless MCP 服务
.venv\Scripts\python.exe -m pytest         # 运行单元测试
.venv\Scripts\python.exe -m ruff check src tests  # 静态代码检查
```

- **完全后台运行**：支持 Windows `ChildSession` 隔离后台（含 `ok-manager` 子会话内调度），以及非 `ChildSession` 普通桌面的 `WGC` + `PPInteraction` 无感后台，详见 [完全后台运行与 ChildSession 架构指南](docs/background-and-child-session.md)。
- **AI 协作与开发规范**：见 [AGENTS.md](AGENTS.md)、[系统架构设计](docs/architecture.md) 与 [AI 自动化与开发闭环指南](docs/ai-automation.md)。
- **新增任务**：在 `src/tasks/` 继承 `BasePPTask`，到 `src/config.py` 登记；模板采用 `ok_templates/` + `assets/templates/` Split 管线。

## 用到什么

- [ok-script](https://github.com/ok-oldking/ok-script) —— 框架本体，截图、识别、输入、任务调度、界面都靠它。
- [OnnxOCR](https://github.com/ok-oldking/OnnxOCR) —— 中文 OCR，走 OpenVINO。
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) —— 界面组件。
- [PyAppify](https://github.com/ok-oldking/pyappify) —— 打包成 exe、自动更新。
- [AutoSplit](https://github.com/Toufool/AutoSplit) —— 模板切图的思路。

## 参考项目

- [MaaPetit](https://github.com/architect9331/MaaPetit) —— 同一个游戏的 MaaFramework 助手，功能范围和游戏术语照它来。
- [ok-ap](https://github.com/longer-sausage/ok-ap) —— 《蓝色星原：旅谣》，工程结构和任务组织。
- [ok-nte](https://github.com/BnanZ0/ok-nte) —— 《异环》，配置、多语言和文档。
- [ok-use](https://github.com/ok-oldking/ok-use) —— Windows 桌面自动化，调界面和验收时用。

## 免责声明

> [!CAUTION]
> 开源免费，仅供学习交流。程序只通过画面和键鼠与游戏交互，但任何第三方自动化工具都有被封号的可能，后果自负。

> [!WARNING]
> 《星布谷地》、Petit Planet 是 HoYoverse 的商标。本项目是个人作品，和 HoYoverse 没有任何关系。

## 许可证

本项目源代码采用 **[AGPL-3.0-only](LICENSE)**。第三方依赖及素材按各自的许可证执行。

---

<div align="center">

先把日常和钓鱼跑通，再谈别的。<br>
<sub>日常和钓鱼跑通之前，别的都往后排。有截图或想要的功能，直接开 issue。</sub>

</div>
