# maa-mys

[English](../README.md) | 繁體中文 | [简体中文](README.zh-CN.md)

基於 **MaaFramework (Python SDK)** OCR 與 UI 自動化、**scrcpy-server** 及 **FastAPI** 的**國服米遊社 App（`com.mihoyo.hyperion`）每日自動簽到工具**，專為 `redroid` Android 容器設計（支援 `linux/arm64` 與 `linux/amd64`），以純 UI 識別取代逆向 App 私有 API。

---

## 開發進度

| 類別 | 模組 / 功能 | 狀態 | 說明 |
| :--- | :--- | :--- | :--- |
| **核心** | 專案與 OCR 環境 | ✅ 完成 | `uv` 環境、`maafw`、PP-OCR 中文模型、`EncodeToFileAndPull` 截圖（`720x1280` 豎屏） |
| **核心** | 設定與狀態管理 | ✅ 完成 | `config.yaml.example`、`.gitignore`、`MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH`、秘鑰遮罩 |
| **執行器** | 每日簽到 Pipeline | ✅ 完成 | 啟動／更新邀請（`下次再说` / `X` 圖示）彈窗關閉、頂部欄 OCR 切換分區（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）、「签到福利」最長 30 秒輪詢與 3 次返回重試、帳號與狀態載入額外等待（30s/12s）、未綁定/未登入偵測、完成後退出 App |
| **安全** | 人機驗證防護 | ✅ 完成 | 偵測到滑塊或安全驗證即安全中止並保留當前畫面，絕不嘗試破解或繞過 |
| **排程與通知** | 定時排程、自動重試與推送 | ✅ 完成 | APScheduler 每日定時（預設 `00:05` `Asia/Hong_Kong`）、失敗分區 5 分鐘後單獨自動重試（最多 3 次）、Telegram 與 Bark 推送 |
| **Web 控制台** | 面板與系統設定 | ✅ 完成 | FastAPI（`18331`）、離線 Pico CSS v2 + Alpine.js（`zh-TW` / `zh-CN` / `en`）、SSE 實時日誌、`<dialog>` 設定視窗與測試推送、可選 `web.auth_token` |
| **Web 控制台** | 實時畫面與遙控 | ✅ 完成 | 內建 `scrcpy-server 4.0` + `PyAV` MJPEG 串流，支援三段模式下拉切換（`Auto` / `開啟` / `關閉`，預設 `Auto` 僅運行時開啟）、網頁點擊／拖曳滑動與返回／主頁／多工遙控按鍵 |
| **部署與測試** | Docker 與單元測試 | ✅ 完成 | `Dockerfile`、`docker-compose.yml`（已於 RK3588 `aarch64` 實機驗證）、`unittest` 測試套件（`16` 項測試全數通過） |

---

## 功能特色

- **純 UI + OCR 自動化**：使用 MaaFramework `OCR` 配合比例 ROI 識別文字，減少對固定座標的依賴，亦無需逆向 API。
- **多遊戲分區支援**：可於 `config.yaml` 自訂啟用簽到的遊戲分區（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`），並支援單獨執行指定分區。
- **WebView 容錯與失敗自動重試**：進入「签到福利」最長輪詢 30 秒並支援 3 次返回重試；若 WebView 帳號綁定或天數延遲載入，額外等待最多 30 秒確認；任何分區標記 `failed` 時會於退出 App 後排程 5 分鐘單獨重試（最多 3 次）。
- **安全邊界**：如遇到滑塊或人機驗證，立即安全中止並保留畫面，不作任何自動破解。
- **Live Screen 串流與遙控**：支援 `Auto`（僅運行時開啟）、`開啟`（網頁連接時開啟）、`關閉`（任何時候關閉）三種模式，並可直接於瀏覽器點擊／滑動操作裝置。

---

## 快速開始

### 1. 環境需求

- Python `>=3.13` 與 [`uv`](https://docs.astral.sh/uv/)（或 Docker + Docker Compose）
- 系統已安裝 `adb`（並能連接至 `redroid` 實例，例如 `192.168.5.20:5550`）
- 裝置已安裝並登入國服米遊社（`com.mihoyo.hyperion`）

### 2. 本機啟動（`uv`）

```bash
cp config.yaml.example config.yaml
# 編輯 config.yaml 設定 ADB 位址、遊戲分區、排程與通知
uv sync

# 啟動 Web 控制台與每日排程 (http://0.0.0.0:18331)
uv run python -m src.web
```

或使用 CLI 執行：

```bash
# 執行所有已啟用遊戲並發送通知
uv run python -m src.runner --notify

# 只執行單一遊戲分區
uv run python -m src.runner --game 原神

# 只啟動無介面定時排程服務
uv run python -m src.scheduler
```

### 3. Docker Compose 部署

```bash
cp config.yaml.example config.yaml
mkdir -p data
docker compose up -d --build
```

啟動後於瀏覽器開啟 `http://<host>:18331`。

### 4. 執行單元測試

```bash
uv run python -m unittest discover -s tests -v
```

---

## 專案結構

```text
maa-mys/
├── assets/
│   ├── scrcpy-server           # scrcpy-server 4.0 執行檔
│   └── resource/
│       ├── model/ocr/          # PP-OCR 模型
│       └── pipeline/main.json  # MaaFramework Pipeline 資源
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML 設定讀寫與秘鑰遮罩
│   ├── notify.py               # Telegram / Bark 推送通知
│   ├── scheduler.py            # APScheduler 每日排程 (00:05) 與 5 分鐘重試排程
│   ├── stream.py               # ScrcpyStreamer (scrcpy-server + PyAV -> JPEG)
│   ├── runner/
│   │   ├── checkin.py          # OCR 導航、彈窗關閉、30s 重試與人機驗證防護
│   │   ├── cli.py              # CLI 入口 (--game, --notify)
│   │   ├── device.py           # 線程安全 MaaFramework DeviceSession
│   │   ├── orchestrator.py     # 多分區編排與 App 生命週期
│   │   ├── state.py            # RunState 與原子化 JSON 持久化
│   │   └── stats.py            # 各分區簽到統計 (.stats.json)
│   └── web/
│       ├── routes_core.py      # 主頁、狀態/SSE、設定、啟動/停止與測試推送 API
│       ├── routes_media.py     # MJPEG 串流、串流模式與點擊/滑動/按鍵遙控 API
│       ├── runtime.py          # WebRuntime 與 SSEBroker
│       ├── schemas.py          # Pydantic 驗證模型
│       └── server.py           # FastAPI 應用與 auth_token 驗證中間件
├── static/
│   ├── index.html              # 零構建 Alpine.js + Pico CSS v2 控制台
│   ├── css/app.css
│   ├── vendor/                 # 離線版 alpine.min.js 與 pico.min.css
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
