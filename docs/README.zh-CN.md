# maa-mys

[English](../README.md) | [繁體中文](README.zh-TW.md) | 简体中文

基于 **MaaFramework (Python SDK)** OCR 与 UI 自动化控制的**国服米游社 App（`com.mihoyo.hyperion`）每日自动签到工具**，专为 `redroid` Android 容器设计，以纯 UI 识别取代逆向 App 私有 API。

---

## 开发进度

| 类别 | 模块 / 功能 | 状态 | 说明 |
| :--- | :--- | :--- | :--- |
| **核心** | 项目与 OCR 环境 | ✅ 完成 | `uv` 环境、`maafw`、PP-OCR 中文模型、`EncodeToFileAndPull` 截图（`720x1280` 竖屏） |
| **核心** | 配置与状态管理 | ✅ 完成 | `config.yaml.example`、`.gitignore`、支持 `MAA_MYS_DATA_DIR` / `MAA_MYS_CONFIG_PATH` |
| **执行器** | 每日签到 Pipeline | ✅ 完成 | 启动清弹窗、顶部栏 OCR 切换分区（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）、“签到福利”最长 30 秒轮询与 3 次返回重试、累计天数签到、未绑定/未登录检测、完成后退出 App |
| **安全** | 人机验证防护 | ✅ 完成 | 检测到滑块或安全验证即安全中止并保留截图，绝不尝试破解或绕过 |
| **Web 控制台** | 面板、Live Screen 与排程 | 🚧 计划中 | FastAPI（`18331`）、离线 Alpine.js + Pico CSS（`zh-TW`/`zh-CN`/`en`）、`scrcpy-server` + `PyAV` 实时串流与遥控、APScheduler（`00:05`）、Telegram/Bark 推送、`auth_token` |
| **部署与测试** | Docker 与单元测试 | 🚧 计划中 | `Dockerfile`、`docker-compose.yml`、`unittest` 测试套件 |

---

## 功能特色

- **纯 UI + OCR 自动化**：使用 MaaFramework `OCR` 配合比例 ROI 识别文字，减少对固定坐标的依赖，也无需逆向 API。
- **多游戏分区支持**：可在 `config.yaml` 自定义启用签到的游戏分区（`崩坏3`、`原神`、`崩坏：星穹铁道`、`绝区零`）。
- **WebView 加载重试机制**：进入“签到福利”最长轮询等待 30 秒；若遇到白屏或超时，会自动返回重试最多 3 次，仍失败则跳过并标记为 `failed`。
- **安全边界**：如遇到滑块或人机验证，立即安全中止并保留当前画面截图，不作任何自动破解。

---

## 快速开始

### 1. 环境要求

- Python `>=3.13` 与 [`uv`](https://docs.astral.sh/uv/)
- 系统已安装 `adb`（并能连接至 `redroid` 实例，例如 `192.168.5.20:5550`）
- 设备已安装并登录国服米游社（`com.mihoyo.hyperion`）

### 2. 安装与配置

```bash
cp config.yaml.example config.yaml
# 编辑 config.yaml 设置 ADB 地址与要签到的游戏分区
uv sync
```

### 3. 运行签到

运行所有已启用的游戏分区：

```bash
uv run python -m src.runner
```

仅运行单个游戏分区：

```bash
uv run python -m src.runner --game 原神
```

---

## 项目结构

```text
maa-mys/
├── assets/
│   ├── scrcpy-server
│   └── resource/
│       ├── model/ocr/          # PP-OCR 模型
│       └── pipeline/main.json  # MaaFramework Pipeline 资源
├── docs/
│   ├── README.zh-TW.md
│   └── README.zh-CN.md
├── src/
│   ├── config.py               # YAML 配置读写与密钥遮罩
│   └── runner/
│       ├── checkin.py          # OCR 导航、30s/3次 WebView 重试与人机验证防护
│       ├── cli.py              # CLI 入口 (--game)
│       ├── device.py           # 线程安全 MaaFramework DeviceSession
│       ├── orchestrator.py     # 多分区编排与 App 生命周期
│       ├── state.py            # RunState 与原子化 JSON 持久化
│       └── stats.py            # 各分区签到统计 (.stats.json)
├── config.yaml.example
└── pyproject.toml
```
