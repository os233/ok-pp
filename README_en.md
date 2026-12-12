<div align="center">

<img src="docs/banner.jpg" alt="ok-pp — Petit Planet automation" width="100%">

# ok-pp

<p><b>Windows background automation for the global client of Petit Planet (星布谷地).</b></p>
<p>Built on ok-script · Screen recognition and standard input interfaces</p>

[简体中文](README.md) · **English**

[![Status](https://img.shields.io/badge/status-in_development-F5C842?style=flat-square&labelColor=5B8BA8)](#overview)
[![Platform](https://img.shields.io/badge/platform-Windows-BFDDEB?style=flat-square&labelColor=5B8BA8)](#quick-start)
[![Python](https://img.shields.io/badge/Python-3.12-F6E7B0?style=flat-square&labelColor=5B8BA8)](#quick-start)
[![Client](https://img.shields.io/badge/client-Global-A8D5BA?style=flat-square&labelColor=5B8BA8)](#overview)
[![Framework](https://img.shields.io/badge/framework-ok--script-E8A0A8?style=flat-square&labelColor=5B8BA8)](https://github.com/ok-oldking/ok-script)
[![License](https://img.shields.io/badge/license-AGPL--3.0-D9E8F5?style=flat-square&labelColor=5B8BA8)](#license)

[Quick start](#quick-start) · [Usage](#usage) · [Features](#implemented-features) · [Report an issue](https://github.com/os233/ok-pp/issues)

</div>

> [!NOTE]
> **Preparing the first release.** Launching, daily rewards, fishing, navigation and resident assists are implemented, with uneven live test coverage. The current target is the global client with a Simplified Chinese UI in a 16:9 window. This guide covers running from source.

## Overview

ok-pp uses screenshots, OCR and standard mouse/keyboard interfaces to automate repeated actions in *Petit Planet*. It does not read game memory, modify game files or inject into processes. It runs on the normal Windows desktop or in an isolated Windows `ChildSession`.

The separate mainland China client is outside the project scope. Templates and OCR target the Simplified Chinese interface; this does not establish live compatibility with every server or display setup. The English README describes the tool; it does not add English game UI support.

## Documentation

| Goal | Start here |
| --- | --- |
| Run for the first time | [Quick start](#quick-start) → [Usage](#usage) |
| Check available tasks | [Implemented features](#implemented-features) |
| Understand background input and isolation | [Background & ChildSession guide](docs/background-and-child-session.md) |
| Understand modules and startup dependencies | [Architecture](docs/architecture.md) |
| Use MCP and AI development tools | [AI automation guide](docs/ai-automation.md) |
| Contribute | [Contributing](CONTRIBUTING.md) → [Project rules](AGENTS.md) |
| Find guides and historical evidence | [Documentation index](docs/README.md) · [Acceptance records](docs/records/README.md) |
| Report a problem | [GitHub Issues](https://github.com/os233/ok-pp/issues) |

Technical guides and contribution instructions are currently in Chinese.

## Implemented features

| Area | Available behavior | Live coverage |
| --- | --- | --- |
| Launch and connection | Google Play / official launcher / direct launch detection, window binding, entering and closing the game | Google Play cross-session launch has acceptance records; other channels need more coverage |
| Daily rewards | Mail, event check-in, Footprints, collection rewards, bazaar social rewards and gift codes; combined or individual tasks | Implemented; full step-by-step acceptance remains incomplete |
| Fishing | Fixed spot, coastal patrol and bazaar bridge tasks; fish detection, line protection, competing-player avoidance and catch statistics | Coastal catches and a specific rock turnaround in all three modes have records; long runs and more scenes remain unverified |
| Cooking and navigation | Cyan beacon navigation; cooking with purple/gold ingredient protection | Partial navigation and ChildSession cooking acceptance; further modes and ingredient cases need coverage |
| Resident assists | 11 assists controlled from the quick-assist tab | Dialogue has acceptance records; other assists need more coverage |
| Interface | Quick-assist and fishing-report tabs | Implemented, including local statistics export |
| Developer tools | Debug GUI, headless MCP and single-task CLI | Implemented |

[Acceptance records](docs/records/README.md) describe specific scenes and dates, not full coverage of every task and mode. Normal desktop input includes temporary focus borrowing; see the [desktop regression record](docs/records/desktop-background-validation-2026-12-09.md).

Resident assists cover dialogue, pickup, jumping, eating, reeling, clamming, bug catching, rhythm challenges, cooking assistance, Footprints rewards and collection rewards. Trigger tasks are disabled by default; enable the assists you need in 「快捷辅助」 (Quick Assist) or the task page. The legacy `AutoDialogTask` only handles the story's top-right Skip button.

## Quick start

> [!IMPORTANT]
> If the game or launcher runs as administrator, start ok-pp with administrator privileges too. Run the commands below in PowerShell. Reuse an existing `.venv` instead of recreating it.

1. Prepare Windows 10/11 x64 and Python 3.12. Use the global game client, Simplified Chinese UI and a 16:9 window (minimum 1280×720; recommended 1920×1080).
2. Clone and install:

   ```powershell
   git clone https://github.com/os233/ok-pp.git
   cd ok-pp
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Start the GUI:

   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```

4. Check the mode and connection badge in Quick Assist. For an isolated session, connect Child Session and select the `ChildSession` capture method first.
5. Start a task. The launcher tries to bind or start the game if needed. Select Google Play or the official launcher in 「启动方式」 if detection chooses the wrong channel. Keep the game window unminimized.

## Usage

### Entry points

| Entry | Purpose |
| --- | --- |
| `main.py` | User GUI; MCP disabled by default |
| `main_debug.py` | Debug GUI with detailed logging |
| `start_mcp.py` | Headless MCP for developers and AI agents |
| `python -m ok run_task <Task> --config src.config:config` | Headless single-task execution, compatible with ok-manager queues |

### Tasks and tabs

1. Choose tasks on the task page. Launching and binding run automatically when the game is not bound; an existing binding allows the selected task to run directly. For a newly launched game, 「启动后自动进入游戏」 controls automatic entry into the world.
2. Use 「快捷辅助」 (Quick Assist) to toggle the 11 assists or start daily, fishing, cooking and navigation tasks.
3. Use 「渔获日报」 (Fishing Report) for daily catches, totals and species rankings. JSON exports and the ledger stay local.
4. Match 「游戏按键」 (Game Keys) in global settings to any shortcuts you changed in the game.

Common CLI task names include `LauncherTask`, `DailyTask`, `FishingTask`, `CoastalFishingTask`, `BazaarBridgeFishingTask`, `AutoCookTask`, `AutoNavigateTask` and `CloseGameTask`.

```powershell
.\.venv\Scripts\python.exe -m ok run_task DailyTask --config src.config:config
```

The optional `-e` flag asks the framework to close the game and the application on normal completion. Running Close Game alone skips automatic launch. New configurations request a graceful exit. Saved force-close choices remain active and may interrupt saving. Host-controlled ChildSession always requests a graceful close.

Quick Assist shows the selected mode, window connection, pending starts, queued tasks and paused tasks. You can cancel a pending start or stop a running task. A connection badge alone cannot confirm that frames are updating or that the game accepted input.

### Background modes

- **Host-controlled ChildSession:** capture and input pass through an agent in an isolated session. Requires a supported Windows environment, such as Pro, Enterprise or Education.
- **Running inside ChildSession:** when launched there by a scheduler such as ok-manager, the framework uses `WGC` and `PynputInteraction` without nesting another session.
- **Normal desktop** uses WGC for capture and PPInteraction for input. Keep the window unminimized. UI clicks may move the cursor briefly. Movement, camera turns and some shortcuts can temporarily bring the game forward. Auto Navigation holds focus for the entire task.

### Troubleshooting

- **Game window missing:** check that the game is running, unminimized and windowed at 16:9. Match its privilege level.
- **Background keys do nothing:** normal desktop raw input relies on temporary focus borrowing. Consider ChildSession when isolation is required.
- **Recognition errors:** use Simplified Chinese, default brightness and filters, and disable overlays that obscure the game.
- **Game path:** discovered dynamically by `src/core/game_locator.py`; do not copy personal installation paths into public reports.

### Appearance

Choose light, dark or system theme in Settings. Accent colors and window backgrounds depend on the framework and Windows environment; adjusting the theme does not require patching framework code.

### Development checks

```powershell
.\.venv\Scripts\python.exe scripts\check.py
```

This runs Ruff, the full pytest suite, bytecode compilation and whitespace checks. See [Contributing](CONTRIBUTING.md) for environment preparation and [AGENTS.md](AGENTS.md) for individual commands and project constraints.

## Planned work

Feature scope takes inspiration from [MaaPetit](https://github.com/architect9331/MaaPetit), with implementation based on ok-script. Unfinished areas include crop and flower workbenches, offline recipes, more fishing scenes and long-run validation, reduced desktop focus borrowing, additional game UI languages, and release packaging and documentation.

## Bug reports

Open a [GitHub issue](https://github.com/os233/ok-pp/issues) with reproduction steps, expected and actual behavior, version or commit, Windows version, game language and resolution, launch channel, capture method and running mode.

Redact account details, UID, personal paths and tokens before attaching screenshots or log excerpts. Do not upload runtime directories such as `configs/`, `logs/`, `screenshots/` or `user_data/`.

## Disclaimer

> [!CAUTION]
> Free and open source, for learning and discussion. Any third-party automation carries account risk, even when it interacts only through the screen and input devices. Use at your own risk.

> [!WARNING]
> *Petit Planet* and 星布谷地 are HoYoverse trademarks. This is an independent personal project with no affiliation to HoYoverse.

## Acknowledgments

- [ok-script](https://github.com/ok-oldking/ok-script) — capture, recognition, input and task scheduling.
- [OnnxOCR](https://github.com/ok-oldking/OnnxOCR) — Chinese OCR with OpenVINO.
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) — GUI components.
- [PyAppify](https://github.com/ok-oldking/pyappify) — packaging and updates.
- [MaaPetit](https://github.com/architect9331/MaaPetit) informed the checks after casting.
- [better-petit-planet](https://github.com/Sonder9999/better-petit-planet) informed how pickup prompts are tracked across frames.
- The [XXB overview](https://github.com/mywen35-beep/XXB) provided a reference for fishing modes and statistics. [ok-ef](https://github.com/AliceJump/ok-end-field) provided a reference for launcher integration.
- [ok-ww](https://github.com/ok-oldking/ok-wuthering-waves) / [ok-nte](https://github.com/BnanZ0/ok-nte) — documentation references.

## License

Source code is licensed under [AGPL-3.0-only](LICENSE). Third-party dependencies and assets retain their respective licenses.

---

<div align="center">

A small planet, a daily routine of your own.<br>
<sub>Reproducible reports with redacted screenshots are welcome.</sub>

</div>
