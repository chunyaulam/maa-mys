# maa-mys

[English](../README.md) | 繁體中文 | [简体中文](README.zh-CN.md)

基於 **MaaFramework (Python SDK)** OCR 與 UI 自動化控制的**國服米遊社 App（`com.mihoyo.hyperion`）每日自動簽到工具**，專為 `redroid` Android 容器設計，以純 UI 識別取代逆向 App 私有 API。

---

## 開發進度

| 類別 | 模組 / 功能 | 狀態 | 說明 |
| :--- | :--- | :--- | :--- |
| **核心** | 專案與 OCR 環境 | ✅ 完成 | `uv` 環境、`maafw`、PP-OCR 中文模型、`EncodeToFileAndPull` 截圖（`720x1280` 豎屏） |
| **核心** | 設定與狀態管理 | ✅ 完成 | `config.yaml.example`、`.gitignore`、支援 `MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH` |
| **執行器** | 每日簽到 Pipeline | ✅ 完成 | 啟動清彈窗、頂部欄 OCR 切換分區（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）、「签到福利」最長 30 秒輪詢與 3 次返回重試、累計天數簽到、未綁定/未登入偵測、完成後退出 App |
| **安全** | 人機驗證防護 | ✅ 完成 | 偵測到滑塊或安全驗證即安全中止並保留截圖，絕不嘗試破解或繞過 |
| **Web 控制台** | 面板、Live Screen 與排程 | 🚧 計劃中 | FastAPI（`18331`）、離線 Alpine.js + Pico CSS（`zh-TW`/`zh-CN`/`en`）、`scrcpy-server` + `PyAV` 實時串流與遙控、APScheduler（`00:05`）、Telegram/Bark 推送、`auth_token` |
| **部署與測試** | Docker 與單元測試 | 🚧 計劃中 | `Dockerfile`、`docker-compose.yml`、`unittest` 測試套件 |

---

## 功能特色

- **純 UI + OCR 自動化**：使用 MaaFramework `OCR` 配合比例 ROI 識別文字，減少對固定座標的依賴，亦無需逆向 API。
- **多遊戲分區支援**：可於 `config.yaml` 自訂啟用簽到的遊戲分區（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）。
- **WebView 載入重試機制**：進入「签到福利」最長輪詢等待 30 秒；若遇到白屏或超時，會自動返回重試最多 3 次，仍失敗則跳過並標記為 `failed`。
- **安全邊界**：如遇到滑塊或人機驗證，立即安全中止並保留當前畫面截圖，不作任何自動破解。

---

## 快速開始

### 1. 環境需求

- Python `>=3.13` 與 [`uv`](https://docs.astral.sh/uv/)
- 系統已安裝 `adb`（並能連接至 `redroid` 實例，例如 `192.168.5.20:5550`）
- 裝置已安裝並登入國服米遊社（`com.mihoyo.hyperion`）

### 2. 安裝與設定

```bash
cp config.yaml.example config.yaml
# 編輯 config.yaml 設定 ADB 位址與要簽到的遊戲分區
uv sync
```

### 3. 執行簽到

執行所有已啟用的遊戲分區：

```bash
uv run python -m src.runner
```

只執行單一遊戲分區：

```bash
uv run python -m src.runner --game 原神
```

---

## 專案結構

```text
maa-mys/
├── assets/
│   ├── scrcpy-server
│   └── resource/
│       ├── model/ocr/          # PP-OCR 模型
│       └── pipeline/main.json  # MaaFramework Pipeline 資源
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML 設定讀寫與秘鑰遮罩
│   └── runner/
│       ├── checkin.py          # OCR 導航、30s/3次 WebView 重試與人機驗證防護
│       ├── cli.py              # CLI 入口 (--game)
│       ├── device.py           # 線程安全 MaaFramework DeviceSession
│       ├── orchestrator.py     # 多分區編排與 App 生命週期
│       ├── state.py            # RunState 與原子化 JSON 持久化
│       └── stats.py            # 各分區簽到統計 (.stats.json)
├── config.yaml.example
└── pyproject.toml
```
