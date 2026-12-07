<div align="center">

<img src="docs/banner.jpg" alt="ok-pp: automation script for Petit Planet" width="100%">

# ok-pp — Petit Planet (星布谷地) Windows Background Automation Script

[简体中文](README.md) · **English**

<img src="https://img.shields.io/badge/status-scaffold-F5C842?style=flat-square&labelColor=5B8BA8" alt="status: scaffold">
<img src="https://img.shields.io/badge/platform-Windows-BFDDEB?style=flat-square&labelColor=5B8BA8" alt="platform: Windows">
<img src="https://img.shields.io/badge/Python-3.12-F6E7B0?style=flat-square&labelColor=5B8BA8" alt="Python 3.12">
<img src="https://img.shields.io/badge/framework-ok--script-E8A0A8?style=flat-square&labelColor=5B8BA8" alt="framework: ok-script">
<img src="https://img.shields.io/badge/server-Global-A8D5BA?style=flat-square&labelColor=5B8BA8" alt="server: Global">

</div>

**ok-pp** is a Windows desktop automation script and daily helper bot for HoYoverse's *Petit Planet* (《星布谷地》 / PP) global server, built on ok-script and OnnxOCR (OpenVINO). Using pure screen recognition and simulated mouse/keyboard input—with no memory reading, game file edits, or process injection—it supports unobtrusive background runs and Windows `ChildSession` isolation for game launching, auto-dialogue, and upcoming daily routines.

> [!NOTE]
> **Current status (scaffold):** `ok-script` and the three-mode background interaction layer are up and running, and the task list includes "Launch Game", "Daily", and "Auto Dialogue". Game UI templates have not been captured yet, so every daily step is currently logged as skipped, and launcher / auto-dialogue calibration is still in progress.

<!-- TODO: Add a GUI screenshot or background-run demo GIF here once ready: ![ok-pp GUI demo](docs/screenshot-main.png) -->

## What is this

Screen recognition plus simulated mouse and keyboard, to handle the part of *Petit Planet* you repeat every day: empty the mailbox, tap the check-ins, collect Loomi Footprints, then sit on the shore and fish. No memory reading, no game file changes, no process injection.

The global client uses a HoYoverse Account and has four servers: America, Asia, Europe, and TW/HK/MO. I play on Asia, so templates are built against the Asia Simplified Chinese UI first (16:9 windowed mode); other global servers share the same UI and should work. The CN client 「露卡之心」 is a separate build and out of scope.

### Implemented so far

- **Three-mode background capture & input** — supports Windows `ChildSession` isolated runs (compatible with `ok-manager`) and standard desktop `WGC` + `PPInteraction` unobtrusive background input, verified on a live `PetitPlanet.exe` client.
- **Multi-channel auto-launcher (pending full verification)** — detects Google Play Games on PC, the official launcher (`HYP.exe`), or direct client launch, with background OCR and focus-free CEF clicks.
- **Auto-dialogue prototype (off by default)** — OCR-based top-right "Skip" detection, awaiting live 1920×1080 coordinate calibration.
- **Daily task framework (waiting on templates)** — 6-step scheduler and gift-code deduplication in place for Mail, Event Check-in, Loomi Footprints, Encyclopedia, Galactic Bazaar social rewards, and Gift Codes.
- **Developer & AI agent tooling** — includes `main_debug.py` and a headless MCP server entry (`start_mcp.py`).

## Features

| Area | Tasks | Progress |
| --- | --- | --- |
| Dailies | Mail, event check-in, Loomi Footprints, Encyclopedia, Galactic Bazaar social rewards, gift codes | Task frame done, waiting on templates |
| Launch | Launch Game: detects the Google Play / official launcher channel and starts the client | Written, not fully verified on a live game |
| Resident assist | Auto-dialogue | Written, not calibrated, off by default |
| Resident assist | Pickup, reel, eat, jump, clamming, bug catching, cooking | Planned |
| Fishing | Coastal patrol, bazaar bridge, spot fishing | Planned |
| Navigation | Beacon navigation, travel to Galactic Bazaar or a Neighbor | Planned |
| Workbenches | Crop & compost, flower hybridizing, recipes (offline lookup) | Planned |
| Other | Scheduled runs, hotkeys | Built into ok-script |

The feature list follows [MaaPetit](https://github.com/architect9331/MaaPetit); the implementation uses ok-script instead.

## Design goals

- **See, don't guess** — act only on what's on screen; if something isn't recognized, stop and report instead of clicking blindly.
- **Background when possible** — if the game and ok-script allow it, tasks run without taking your mouse.
- **Chinese first** — templates, OCR, task names, and settings target Simplified Chinese; English comes later.
- **Click, don't type** — pick tasks in ok-script's Qt GUI, no terminal needed.

## Appearance

ok-script currently has no project-level theme or color setting, so the look of the GUI is up to each user:

- **Light / dark** — choose Light, Dark, or Use system setting under Settings.
- **Accent color** — follows Windows "Personalization → Colors → Accent color". To match the banner's slate blue, set a system accent close to `#5B8BA8`; in light mode ok-script darkens the accent automatically so button text stays readable.
- **Window backdrop** — the backdrop option (Mica / Acrylic / None) only appears in Settings on Windows 11; Windows 10 always uses a solid background.

The project will not patch ok-script's UI code just for theming.

## Quick start

> [!TIP]
> Run the game windowed at 1920×1080 (or another 16:9 resolution) with the language set to Simplified Chinese.

```powershell
git clone https://github.com/os233/ok-pp.git
cd ok-pp
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe main.py
```

Without uv: `py -3.12 -m venv .venv`, then `.venv\Scripts\python.exe -m pip install -r requirements.txt`.

> [!IMPORTANT]
> If the game or its launcher (`HYP.exe`) runs as administrator, start ok-pp as administrator too, or it can't interact with their windows. Google Play Games on PC accounts are detected automatically; with the global "启动方式" (Launch Method) setting, ok-pp opens the game launcher through the `googleplaygames://` protocol and clicks "Start Game" for you.

## Directory layout

```text
ok-pp/
├── AGENTS.md                # mandatory rules for AI coding agents; Skills / docs routing
├── main.py                  # end-user Qt GUI entry (MCP off)
├── main_debug.py            # debug entry, more verbose logs
├── start_mcp.py             # headless MCP entry for developers / AI agents
├── .agents/skills/          # project Skills (incl. dynamic discovery of ok-script's bundled Skills)
├── src/
│   ├── config.py            # ok-script config: process, ChildSession, capture, interaction, OCR, task list
│   ├── globals.py           # app-wide singleton (recipe and flower tables later)
│   ├── core/
│   │   └── game_locator.py  # dynamic discovery of game client, launcher, and distribution channel (no hard-coded paths)
│   ├── interaction/
│   │   ├── pp_interaction.py# PPInteraction: non-ChildSession unobtrusive background UI input + dual-channel keyboard
│   │   ├── mouse_blocker.py # WH_MOUSE_LL low-level mouse guard (lease protection + physical motion replay)
│   │   └── window.py        # window lookup, user-activity yielding, work-area bounds, DPI coords, SendInput helpers
│   └── tasks/
│       ├── BasePPTask.py    # shared base task (three-mode background routing, pause-aware loop, game keys)
│       ├── LauncherTask.py  # detects Google Play / official launcher and clicks Start Game in the background
│       ├── DailyTask.py     # dailies
│       └── AutoDialogTask.py# auto-dialogue (trigger task)
├── ok_templates/            # raw full 16:9 screenshots and source COCO annotations
├── assets/
│   ├── templates/           # runtime template PNGs exported by the Split pipeline
│   └── coco_annotations.json# COCO metadata kept for backward compatibility
├── docs/                    # architecture, full background / ChildSession, AI automation docs
├── icons/icon.png
├── tests/                   # pytest unit tests
├── requirements.in          # direct dependencies
├── requirements.txt         # pinned versions
├── pyappify.yml             # PyAppify packaging
└── pyproject.toml
```

`configs/`, `logs/`, and `screenshots/` are created at runtime and are git-ignored.

## Development

```powershell
.venv\Scripts\python.exe main_debug.py     # start the GUI in debug mode
.venv\Scripts\python.exe start_mcp.py      # headless MCP server for developers / AI agents
.venv\Scripts\python.exe -m pytest         # run unit tests
.venv\Scripts\python.exe -m ruff check src tests  # static checks
```

- **Full background running** — supports Windows `ChildSession` isolated background runs (including scheduling inside an `ok-manager` child session), and unobtrusive background runs on a normal desktop via `WGC` + `PPInteraction` without `ChildSession`. See the [full background & ChildSession guide](docs/background-and-child-session.md) (Chinese).
- **AI collaboration and conventions** — see [AGENTS.md](AGENTS.md), [architecture](docs/architecture.md), and the [AI automation & dev loop guide](docs/ai-automation.md) (Chinese).
- **Adding a task** — subclass `BasePPTask` in `src/tasks/` and register it in `src/config.py`; templates use the `ok_templates/` + `assets/templates/` Split pipeline.

## Built with

- [ok-script](https://github.com/ok-oldking/ok-script) — the framework: capture, recognition, input, scheduling, GUI.
- [OnnxOCR](https://github.com/ok-oldking/OnnxOCR) — Chinese OCR on OpenVINO.
- [PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) — GUI components.
- [PyAppify](https://github.com/ok-oldking/pyappify) — exe packaging and auto-update.
- [AutoSplit](https://github.com/Toufool/AutoSplit) — ideas for template slicing.

## Reference projects

- [MaaPetit](https://github.com/architect9331/MaaPetit) — a MaaFramework assistant for the same game; feature scope and terminology.
- [ok-ap](https://github.com/longer-sausage/ok-ap) — *Azur Promilia*; project layout and task organization.
- [ok-nte](https://github.com/BnanZ0/ok-nte) — *Neverness To Everness*; config, i18n, and docs.
- [ok-use](https://github.com/ok-oldking/ok-use) — Windows desktop automation, used for UI work and acceptance checks.

## Disclaimer

> [!CAUTION]
> Free and open source, for learning only, no commercial use. The script talks to the game only through the screen and input devices, but any third-party automation can get an account banned. Use at your own risk.

> [!WARNING]
> *Petit Planet* and 星布谷地 are trademarks of HoYoverse. This is a personal project with no affiliation to HoYoverse.

## License

Not chosen yet; it will be added before the first usable release. Until then, all rights reserved. Third-party dependencies keep their own licenses.

---

<div align="center">

Get dailies and fishing working first, then the rest.<br>
<sub>Until dailies and fishing work, everything else waits. Screenshots or feature requests: open an issue.</sub>

</div>
