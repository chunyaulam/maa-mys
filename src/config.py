import copy
import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MAA_MYS_DATA_DIR", str(PROJECT_ROOT)))
CONFIG_PATH = Path(os.environ.get("MAA_MYS_CONFIG_PATH", str(PROJECT_ROOT / "config.yaml")))
RESOURCE_PATH = PROJECT_ROOT / "assets" / "resource"

MASK_PLACEHOLDER = "********"

DEFAULT_GAMES = [
    {"name": "崩坏3", "enabled": True},
    {"name": "原神", "enabled": True},
    {"name": "崩坏：星穹铁道", "enabled": True},
    {"name": "绝区零", "enabled": True},
]

DEFAULT_CONFIG: dict[str, Any] = {
    "device": {
        "adb_path": "adb",
        "address": "192.168.5.20:5550",
        "package": "com.mihoyo.hyperion",
    },
    "checkin": {
        "games": copy.deepcopy(DEFAULT_GAMES),
        "timeout_seconds": 180,
    },
    "schedule": {
        "enabled": True,
        "cron": "05 00 * * *",
        "timezone": "Asia/Hong_Kong",
    },
    "notify": {
        "telegram": {
            "enabled": False,
            "bot_token": "",
            "chat_id": "",
        },
        "bark": {
            "enabled": False,
            "server": "https://api.day.app",
            "device_key": "",
        },
    },
    "web": {
        "host": "0.0.0.0",
        "port": 18331,
        "auth_token": "",
        "language": "zh-TW",
        "stream_mode": "auto",
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load configuration from YAML file merged with defaults."""
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found: {path}. Copy config.yaml.example to config.yaml first."
        )
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid config format in {path}: expected mapping")
    return _deep_merge(DEFAULT_CONFIG, raw)


def save_config(data: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    """Persist configuration to YAML file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def mask_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of config with sensitive secrets masked."""
    masked = copy.deepcopy(cfg)
    tg = masked.get("notify", {}).get("telegram", {})
    if tg.get("bot_token"):
        tg["bot_token"] = MASK_PLACEHOLDER
    bark = masked.get("notify", {}).get("bark", {})
    if bark.get("device_key"):
        bark["device_key"] = MASK_PLACEHOLDER
    web = masked.get("web", {})
    if web.get("auth_token"):
        web["auth_token"] = MASK_PLACEHOLDER
    return masked


def unmask_secrets(incoming: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    """Restore masked secret fields from existing config when placeholder is sent."""
    merged = copy.deepcopy(incoming)
    in_tg = merged.setdefault("notify", {}).setdefault("telegram", {})
    ex_tg = existing.get("notify", {}).get("telegram", {})
    if in_tg.get("bot_token") == MASK_PLACEHOLDER:
        in_tg["bot_token"] = ex_tg.get("bot_token", "")

    in_bark = merged.setdefault("notify", {}).setdefault("bark", {})
    ex_bark = existing.get("notify", {}).get("bark", {})
    if in_bark.get("device_key") == MASK_PLACEHOLDER:
        in_bark["device_key"] = ex_bark.get("device_key", "")

    in_web = merged.setdefault("web", {})
    ex_web = existing.get("web", {})
    if in_web.get("auth_token") == MASK_PLACEHOLDER:
        in_web["auth_token"] = ex_web.get("auth_token", "")
    return merged
