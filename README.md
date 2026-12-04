# maa-mys

English | [繁體中文](docs/README.zh-TW.md) | [简体中文](docs/README.zh-CN.md)

Automated daily check-in tool for the **Miyoushe (CN) Android app** (`com.mihoyo.hyperion`) powered by **MaaFramework (Python SDK)** OCR & UI automation, designed for `redroid` Android containers instead of reverse-engineering private app APIs.

---

## Development Progress

| Category | Module / Feature | Status | Details |
| :--- | :--- | :--- | :--- |
| **Core** | Project & OCR Setup | ✅ Done | `uv` environment, `maafw`, PP-OCR Chinese models, `EncodeToFileAndPull` screencap (`720x1280` portrait) |
| **Core** | Config & State | ✅ Done | `config.yaml.example`, `.gitignore`, `MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH` support |
| **Runner** | Daily Check-In Pipeline | ✅ Done | Startup popup dismissal, OCR top-bar tab switching (`崩坏3`, `原神`, `崩坏：星穹铁道`, `绝区零`), `签到福利` 30s polling with 3x back-retry, cumulative-day check-in, `unbound` / `not_logged_in` detection, `stop_app` exit |
| **Safety** | Captcha Guard | ✅ Done | Detects human verification / slider captcha via OCR and aborts safely without attempting to bypass |
| **Web UI** | Dashboard, Live Screen & Schedule | 🚧 Planned | FastAPI (`18331`), offline Alpine.js + Pico CSS (`zh-TW`/`zh-CN`/`en`), `scrcpy-server` + `PyAV` Live Screen, APScheduler (`00:05`), Telegram/Bark push, `auth_token` |
| **Deploy & Tests** | Docker & Unit Tests | 🚧 Planned | `Dockerfile`, `docker-compose.yml`, `unittest` suite |

---

## Features

- **Pure UI + OCR Automation**: Uses MaaFramework `OCR` with proportional ROIs instead of hardcoded coordinates or reverse-engineered API requests.
- **Multi-Game Partition Support**: Configurable list of games in `config.yaml` (`崩坏3`, `原神`, `崩坏：星穹铁道`, `绝区零`).
- **Resilient WebView Loading**: Polls up to 30 seconds for `签到福利` to render; if stuck on a white screen, presses Back and retries up to 3 times before skipping and marking `failed`.
- **Safety Boundary**: Immediately aborts and preserves the screenshot if a slider or human verification challenge appears—never attempts to solve or bypass CAPTCHAs.

---

## Quick Start

### 1. Prerequisites

- Python `>=3.13` and [`uv`](https://docs.astral.sh/uv/)
- `adb` available in `PATH` (connected to your `redroid` instance, e.g. `192.168.5.20:5550`)
- Miyoushe CN (`com.mihoyo.hyperion`) installed and logged in on the Android device

### 2. Install & Configure

```bash
cp config.yaml.example config.yaml
# Edit config.yaml to set your ADB address and enabled games
uv sync
```

### 3. Run Check-In

Run all enabled games:

```bash
uv run python -m src.runner
```

Run a single game partition:

```bash
uv run python -m src.runner --game 原神
```

---

## Project Structure

```text
maa-mys/
├── assets/
│   ├── scrcpy-server
│   └── resource/
│       ├── model/ocr/          # PP-OCR models
│       └── pipeline/main.json  # MaaFramework pipeline resource
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML config loader/saver & secret masking
│   └── runner/
│       ├── checkin.py          # OCR UI navigation, 30s/3x WebView retry & captcha guard
│       ├── cli.py              # CLI entrypoint (--game)
│       ├── device.py           # Thread-safe MaaFramework DeviceSession
│       ├── orchestrator.py     # Multi-game runner & app lifecycle
│       ├── state.py            # RunState & atomic JSON persistence
│       └── stats.py            # Per-game check-in stats (.stats.json)
├── config.yaml.example
└── pyproject.toml
```
