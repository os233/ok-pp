<div align="center">

<img src="docs/banner.jpg" alt="ok-pp: automation script for Petit Planet" width="100%">

[简体中文](README.md) · **English**

<img src="https://img.shields.io/badge/status-scaffold-F5C842?style=flat-square&labelColor=5B8BA8" alt="status: scaffold">
<img src="https://img.shields.io/badge/platform-Windows-BFDDEB?style=flat-square&labelColor=5B8BA8" alt="platform: Windows">
<img src="https://img.shields.io/badge/Python-3.12-F6E7B0?style=flat-square&labelColor=5B8BA8" alt="Python 3.12">
<img src="https://img.shields.io/badge/framework-ok--script-E8A0A8?style=flat-square&labelColor=5B8BA8" alt="framework: ok-script">
<img src="https://img.shields.io/badge/server-Global-A8D5BA?style=flat-square&labelColor=5B8BA8" alt="server: Global">

</div>

> [!NOTE]
> The scaffold is up: ok-script starts, and the task list shows "Daily" and "Auto Dialogue". Game UI templates haven't been captured yet, so every daily step is currently logged as skipped.

## What is this

Screen recognition plus simulated mouse and keyboard, to handle the part of *Petit Planet* you repeat every day: empty the mailbox, tap the check-ins, collect Loomi Footprints, then sit on the shore and fish. No memory reading, no game file changes, no process injection.

The global client uses a HoYoverse Account and has four servers: America, Asia, Europe, and TW/HK/MO. I play on Asia, so templates are built against the Asia Simplified Chinese UI first; other servers share the same UI and should work. The CN client 「露卡之心」 is a separate build and out of scope.

## Features

| Area | Tasks | Progress |
| --- | --- | --- |
| Dailies | Mail, event check-in, Loomi Footprints, Encyclopedia, Galactic Bazaar social rewards, gift codes | Task frame done, waiting on templates |
| Resident assist | Auto-dialogue | Written, not calibrated, off by default |
| Resident assist | Pickup, reel, eat, jump, clamming, bug catching, cooking | Planned |
| Fishing | Coastal patrol, bazaar bridge, spot fishing | Planned |
| Navigation | Beacon navigation, travel to Galactic Bazaar or a Neighbor | Planned |
| Workbenches | Crop & compost, flower hybridizing, recipes (offline lookup) | Planned |
| Other | Game launch/close, scheduled runs, hotkeys | Built into ok-script |

The feature list follows [MaaPetit](https://github.com/architect9331/MaaPetit); the implementation uses ok-script instead.

## Design goals

- **See, don't guess** — act only on what's on screen; if something isn't recognized, stop and report instead of clicking blindly.
- **Background when possible** — if the game and ok-script allow it, tasks run without taking your mouse.
- **Chinese first** — templates, OCR, task names, and settings target Simplified Chinese; English comes later.
- **Click, don't type** — pick tasks in ok-script's Qt GUI, no terminal needed.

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
> If the game runs as administrator, start ok-pp as administrator too, or its input won't reach the game window.

## Directory layout

```text
ok-pp/
├── main.py                  # entry point
├── main_debug.py            # debug entry: verbose logs, auto-crops templates
├── src/
│   ├── config.py            # ok-script config: process, capture, interaction, OCR, task list
│   ├── globals.py           # app-wide singleton (recipe and flower tables later)
│   ├── interaction/
│   │   ├── pp_interaction.py# PPInteraction: Unity background cursor-borrow UI + foreground scancode keys
│   │   ├── mouse_blocker.py # WH_MOUSE_LL mouse hook to block physical jitter while borrowing cursor
│   │   └── window.py        # window lookup, safe focus, Per-Monitor DPI coords, SendInput helpers
│   └── tasks/
│       ├── BasePPTask.py    # base task, reads game key bindings
│       ├── DailyTask.py     # dailies
│       └── AutoDialogTask.py# auto-dialogue (trigger task)
├── assets/
│   └── coco_annotations.json# template annotations (COCO)
├── icons/icon.png
├── docs/banner.jpg          # README banner
├── tests/                   # pytest
├── requirements.in          # direct dependencies
├── requirements.txt         # pinned versions
├── pyappify.yml             # PyAppify packaging
└── pyproject.toml
```

`configs/`, `logs/`, and `screenshots/` are created at runtime and are git-ignored.

## Development

```powershell
.venv\Scripts\python.exe main_debug.py     # start in debug mode
.venv\Scripts\python.exe -m pytest         # run tests
```

To add a task, subclass `BasePPTask` in `src/tasks/` and register it under `onetime_tasks` or `trigger_tasks` in `src/config.py`. Templates are annotated on 1920×1080 screenshots in `assets/coco_annotations.json`. For UI work you can connect ok-script's MCP; see its [docs](https://github.com/ok-oldking/ok-script#connect-through-mcp).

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
- [ok-use](https://github.com/ok-oldking/ok-use) — Windows desktop automation, used for UI checks.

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
