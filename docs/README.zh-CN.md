# maa-mys

[English](../README.md) | [繁體中文](README.zh-TW.md) | 简体中文

基于 **MaaFramework (Python SDK)** OCR 与 UI 自动化、**scrcpy-server** 及 **FastAPI** 的**国服米游社 App（`com.mihoyo.hyperion`）每日自动签到工具**，专为 `redroid` Android 容器设计（支持 `linux/arm64` 与 `linux/amd64`），以纯 UI 识别取代逆向 App 私有 API。

---

## 开发进度

| 类别 | 模块 / 功能 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| **核心** | 项目与 OCR 环境 | ✅ 完成 | `uv` 环境、`maafw`、PP-OCR 中文模型、`EncodeToFileAndPull` 截图（`720x1280` 竖屏） |
| **核心** | 配置与状态管理 | ✅ 完成 | `config.yaml.example`、`.gitignore`、`MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH`、密钥遮罩 |
| **执行器** | 每日签到 Pipeline | ✅ 完成 | 启动／更新邀请（`下次再说` / `X` 图标）弹窗关闭、顶部栏 OCR 切换分区（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）、“签到福利”最长 30 秒轮询与 3 次返回重试、账号与状态加载额外等待（30s/12s）、未绑定/未登录检测、完成后退出 App |
| **安全** | 人机验证防护 | ✅ 完成 | 检测到滑块或安全验证即安全中止并保留当前画面，绝不尝试破解或绕过 |
| **排程与通知** | 定时排程、自动重试与推送 | ✅ 完成 | APScheduler 每日定时（默认 `00:05` `Asia/Hong_Kong`）、失败分区 5 分钟后单独自动重试（最多 3 次）、Telegram 与 Bark 推送 |
| **Web 控制台** | 面板与系统设置 | ✅ 完成 | FastAPI（`18331`）、离线 Pico CSS v2 + Alpine.js（`zh-TW` / `zh-CN` / `en`）、SSE 实时日志、`<dialog>` 设置弹窗与测试推送、可选 `web.auth_token` |
| **Web 控制台** | 实时画面与遥控 | ✅ 完成 | 内置 `scrcpy-server 4.0` + `PyAV` MJPEG 串流，支持三段模式下拉切换（`Auto` / `开启` / `关闭`，默认 `Auto` 仅运行时开启）、网页点击／拖拽滑动与返回／主页／多任务遥控按键 |
| **部署与测试** | Docker 与单元测试 | ✅ 完成 | `Dockerfile`、`docker-compose.yml`（已于 RK3588 `aarch64` 实机验证）、`unittest` 测试套件（`16` 项测试全部通过） |

---

## 功能特色

- **纯 UI + OCR 自动化**：使用 MaaFramework `OCR` 配合比例 ROI 识别文字，减少对固定坐标的依赖，也无需逆向 API。
- **多游戏分区支持**：可在 `config.yaml` 自定义启用签到的游戏分区（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`），并支持单独运行指定分区。
- **WebView 容错与失败自动重试**：进入“签到福利”最长轮询 30 秒并支持 3 次返回重试；若 WebView 账号绑定或天数延迟加载，额外等待最多 30 秒确认；任何分区标记 `failed` 时会在退出 App 后排程 5 分钟单独重试（最多 3 次）。
- **安全边界**：如遇到滑块或人机验证，立即安全中止并保留画面，不作任何自动破解。
- **Live Screen 串流与遥控**：支持 `Auto`（仅运行时开启）、`开启`（网页连接时开启）、`关闭`（任何时候关闭）三种模式，并可直接在浏览器点击／滑动操作设备。

---

## 快速开始

### 1. 环境要求

- Python `>=3.13` 与 [`uv`](https://docs.astral.sh/uv/)（或 Docker + Docker Compose）
- 系统已安装 `adb`（并能连接至 `redroid` 实例，例如 `192.168.5.20:5550`）
- 设备已安装并登录国服米游社（`com.mihoyo.hyperion`）

### 2. 本地启动（`uv`）

```bash
cp config.yaml.example config.yaml
# 编辑 config.yaml 设置 ADB 地址、游戏分区、排程与通知
uv sync

# 启动 Web 控制台与每日排程 (http://0.0.0.0:18331)
uv run python -m src.web
```

或使用 CLI 运行：

```bash
# 运行所有已启用游戏并发送通知
uv run python -m src.runner --notify

# 仅运行单个游戏分区
uv run python -m src.runner --game 原神

# 仅启动无界面定时排程服务
uv run python -m src.scheduler
```

### 3. Docker Compose 部署

```bash
cp config.yaml.example config.yaml
mkdir -p data
docker compose up -d --build
```

启动后在浏览器打开 `http://<host>:18331`。

### 4. 运行单元测试

```bash
uv run python -m unittest discover -s tests -v
```

---

## 项目结构

```text
maa-mys/
├── assets/
│   ├── scrcpy-server           # scrcpy-server 4.0 执行文件
│   └── resource/
│       ├── model/ocr/          # PP-OCR 模型
│       └── pipeline/main.json  # MaaFramework Pipeline 资源
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML 配置读写与密钥遮罩
│   ├── notify.py               # Telegram / Bark 推送通知
│   ├── scheduler.py            # APScheduler 每日排程 (00:05) 与 5 分钟重试排程
│   ├── stream.py               # ScrcpyStreamer (scrcpy-server + PyAV -> JPEG)
│   ├── runner/
│   │   ├── checkin.py          # OCR 导航、弹窗关闭、30s 重试与人机验证防护
│   │   ├── cli.py              # CLI 入口 (--game, --notify)
│   │   ├── device.py           # 线程安全 MaaFramework DeviceSession
│   │   ├── orchestrator.py     # 多分区编排与 App 生命周期
│   │   ├── state.py            # RunState 与原子化 JSON 持久化
│   │   └── stats.py            # 各分区签到统计 (.stats.json)
│   └── web/
│       ├── routes_core.py      # 主页、状态/SSE、配置、启动/停止与测试推送 API
│       ├── routes_media.py     # MJPEG 串流、串流模式与点击/滑动/按键遥控 API
│       ├── runtime.py          # WebRuntime 与 SSEBroker
│       ├── schemas.py          # Pydantic 验证模型
│       └── server.py           # FastAPI 应用与 auth_token 验证中间件
├── static/
│   ├── index.html              # 零构建 Alpine.js + Pico CSS v2 控制台
│   ├── css/app.css
│   ├── vendor/                 # 离线版 alpine.min.js 与 pico.min.css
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
