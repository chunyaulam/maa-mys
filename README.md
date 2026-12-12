# maa-mys

English | [繁體中文](docs/README.zh-TW.md) | [简体中文](docs/README.zh-CN.md)

Automated daily check-in tool for the **Miyoushe (CN) Android app** (`com.mihoyo.hyperion`) powered by **MaaFramework (Python SDK)** OCR & UI automation, **scrcpy-server**, and **FastAPI**, designed for `redroid` Android containers (`linux/arm64` & `linux/amd64`) instead of reverse-engineering private app APIs.

---

## Development Progress

| Category | Module / Feature | Status | Details |
| :--- | :--- | :--- | :--- |
| **Core** | Project & OCR Setup | ✅ Done | `uv` environment, `maafw`, PP-OCR Chinese models, `EncodeToFileAndPull` screencap (`720x1280` portrait) |
| **Core** | Config & State | ✅ Done | `config.yaml.example`, `.gitignore`, `MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH`, server-side secret masking |
| **Runner** | Daily Check-In Pipeline | ✅ Done | Startup & update-invite (`下次再说` / `X`) popup dismissal, OCR top-bar tab switching (`崩坏3`, `原神`, `崩坏：星穹铁道`, `绝区零`), `签到福利` 30s polling with 3x back-retry, 30s/12s WebView account/status hydration wait, `unbound` / `not_logged_in` detection, `stop_app` exit |
| **Safety** | Captcha Guard | ✅ Done | Detects human verification / slider captcha via OCR and aborts safely without attempting to bypass |
| **Schedule & Notify** | Cron, Auto-Retry & Push | ✅ Done | APScheduler daily cron (default `00:05` `Asia/Hong_Kong`), automatic 5-minute single-game retry for `failed` partitions (up to 3 times), Telegram & Bark push notifications |
| **Web UI** | Dashboard & Settings | ✅ Done | FastAPI (`18331`), offline Pico CSS v2 + Alpine.js (`zh-TW` / `zh-CN` / `en`), SSE live logs, `<dialog>` Settings modal + Test Push, optional `web.auth_token` |
| **Web UI** | Live Screen & Remote Control | ✅ Done | Built-in `scrcpy-server 4.0` + `PyAV` MJPEG live stream with `auto` / `on` / `off` mode dropdown (`auto` by default: open during runs, closed when idle), web tap/swipe & Back/Home/Recents remote control |
| **Deploy & Tests** | Docker & Unit Tests | ✅ Done | `Dockerfile`, `docker-compose.yml` (verified on RK3588 `aarch64`), `unittest` suite (`16` tests passing) |

---

## Features

- **Pure UI + OCR Automation**: Uses MaaFramework `OCR` with proportional ROIs instead of hardcoded coordinates or reverse-engineered API requests.
- **Multi-Game Partition Support**: Configurable list of games in `config.yaml` (`崩坏3`, `原神`, `崩坏：星穹铁道`, `绝区零`), with single-game or full execution from CLI or Web UI.
- **Resilient WebView Loading & Retries**: Polls up to 30 seconds for `签到福利` to render (with 3x back-retry), waits up to 30 seconds for slow WebView account binding/status hydration, and schedules a 5-minute retry (max 3 times) if any partition fails.
- **Safety Boundary**: Immediately aborts and preserves the screen if a slider or human verification challenge appears—never attempts to solve or bypass CAPTCHAs.
- **Live Screen & Remote Control**: Stream Android screens in the browser (`auto` / `on` / `off`) with click/drag tap-swipe and Android navigation keys for manual login or captcha handling.

---

## Quick Start

### 1. Prerequisites

- Python `>=3.13` and [`uv`](https://docs.astral.sh/uv/) (or Docker + Docker Compose)
- `adb` available in `PATH` (connected to your `redroid` instance, e.g. `192.168.5.20:5550`)
- Miyoushe CN (`com.mihoyo.hyperion`) installed and logged in on the Android device

### 2. Local Run (`uv`)

```bash
cp config.yaml.example config.yaml
# Edit config.yaml to set your ADB address, enabled games, schedule, and notifications
uv sync

# Start the Web Dashboard + Daily Scheduler (http://0.0.0.0:18331)
uv run python -m src.web
```

Or run from CLI directly:

```bash
# Run all enabled games
uv run python -m src.runner --notify

# Run a single game partition
uv run python -m src.runner --game 原神

# Run headless scheduler daemon only
uv run python -m src.scheduler
```

### 3. Docker Compose Deploy

```bash
cp config.yaml.example config.yaml
mkdir -p data
docker compose up -d --build
```

Then open `http://<host>:18331` in your browser.

### 4. Run Unit Tests

```bash
uv run python -m unittest discover -s tests -v
```

---

## Project Structure

```text
maa-mys/
├── assets/
│   ├── scrcpy-server           # scrcpy-server 4.0 binary
│   └── resource/
│       ├── model/ocr/          # PP-OCR models
│       └── pipeline/main.json  # MaaFramework pipeline resource
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML config loader/saver & secret masking
│   ├── notify.py               # Telegram & Bark push notifications
│   ├── scheduler.py            # APScheduler daily cron (00:05) & 5-min retry scheduler
│   ├── stream.py               # ScrcpyStreamer (scrcpy-server + PyAV -> JPEG)
│   ├── runner/
│   │   ├── checkin.py          # OCR navigation, popup dismissal, 30s retry & captcha guard
│   │   ├── cli.py              # CLI entrypoint (--game, --notify)
│   │   ├── device.py           # Thread-safe MaaFramework DeviceSession
│   │   ├── orchestrator.py     # Multi-game runner & app lifecycle
│   │   ├── state.py            # RunState & atomic JSON persistence
│   │   └── stats.py            # Per-game check-in stats (.stats.json)
│   └── web/
│       ├── routes_core.py      # Dashboard HTML, status/SSE, config, run/stop & test push
│       ├── routes_media.py     # MJPEG stream, stream mode, tap/swipe/key remote control
│       ├── runtime.py          # Shared WebRuntime & SSEBroker
│       ├── schemas.py          # Pydantic validation models
│       └── server.py           # FastAPI app & optional auth_token middleware
├── static/
│   ├── index.html              # Zero-build Alpine.js + Pico CSS v2 dashboard
│   ├── css/app.css
│   ├── vendor/                 # Offline alpine.min.js & pico.min.css
│   └── js/                     # ES Modules (api.js, app.js, i18n.js, settings.js, video.js)
├── tests/
│   ├── test_checkin_logic.py
│   ├── test_notify_scheduler.py
│   └── test_web_api.py
├── Dockerfile
├── docker-compose.yml
├── config.yaml.example
└── pyproject.toml
```
