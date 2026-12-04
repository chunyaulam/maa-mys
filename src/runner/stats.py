from datetime import datetime
from typing import Any

from src.runner.state import STATS_PATH, load_json_dict, save_json_dict


def load_stats() -> dict[str, Any]:
    """Load persisted check-in statistics."""
    return load_json_dict(STATS_PATH)


def record_game_result(
    stats: dict[str, Any],
    game_name: str,
    status: str,
    detail: str = "",
) -> dict[str, Any]:
    """Update in-memory and on-disk stats for a game check-in result."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    games = stats.setdefault("games", {})
    games[game_name] = {
        "status": status,
        "detail": detail,
        "updated_at": now_str,
    }
    stats["last_updated"] = now_str
    save_json_dict(STATS_PATH, stats)
    return stats
