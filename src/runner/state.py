import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.config import DATA_DIR

LATEST_SCREENSHOT_PATH = DATA_DIR / "latest_screen.png"
LAST_RUN_PATH = DATA_DIR / ".last_run.json"
STATS_PATH = DATA_DIR / ".stats.json"


@dataclass
class RunState:
    """In-memory execution state shared between the runner and Web UI."""

    running: bool = False
    current_game: str | None = None
    statuses: dict[str, str] = field(default_factory=dict)
    last_completed: dict[str, str] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    logs: list[str] = field(default_factory=list)
    last_error: str | None = None
    captcha_required: bool = False


def load_json_dict(path: Path) -> dict[str, Any]:
    """Read a JSON object from disk, returning an empty dict on error or non-dict payload."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_json_dict(path: Path, data: dict[str, Any]) -> None:
    """Persist a JSON object to disk atomically via a temp file, ignoring write errors."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)
    except Exception:
        pass
