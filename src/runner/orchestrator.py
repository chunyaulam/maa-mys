from datetime import datetime
from typing import Any, Callable

from src.config import load_config
from src.notify import format_run_message, send_notifications
from src.runner.checkin import (
    CaptchaRequiredError,
    CheckinResult,
    checkin_single_game,
    ensure_home_screen,
)
from src.runner.device import DeviceSession
from src.runner.state import LAST_RUN_PATH, RunState, save_json_dict
from src.runner.stats import load_stats, record_game_result


def _notify_if_requested(
    cfg: dict[str, Any],
    results: list[CheckinResult],
    error: str | None,
    captcha_required: bool,
    log: Callable[[str], None],
) -> None:
    statuses = {r.game: r.status for r in results}
    details = {r.game: r.detail for r in results}
    lang = str(cfg.get("web", {}).get("language", "zh-TW"))
    title, body = format_run_message(
        statuses=statuses,
        details=details,
        error=error,
        captcha_required=captcha_required,
        lang=lang,
    )
    send_notifications(cfg, title, body, on_log=log)


def run_checkin(
    cfg: dict[str, Any] | None = None,
    state: RunState | None = None,
    device: DeviceSession | None = None,
    log_fn: Callable[[str], None] | None = None,
    stop_check: Callable[[], bool] | None = None,
    send_notify: bool = False,
    clear_statuses: bool = True,
) -> list[CheckinResult]:
    """Run daily check-in for all enabled games and safely stop the app."""
    cfg = cfg or load_config()
    state = state or RunState()
    log = log_fn or (lambda msg: print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"))
    dev = device or DeviceSession(log)

    state.running = True
    state.last_error = None
    state.captcha_required = False
    if clear_statuses:
        state.statuses = {}
    state.stats = load_stats()

    games_cfg = cfg.get("checkin", {}).get("games", [])
    enabled_games = [g["name"] for g in games_cfg if g.get("enabled", True)]
    results: list[CheckinResult] = []
    package = cfg["device"]["package"]

    try:
        dev.connect(cfg)
        if not ensure_home_screen(dev, package, log):
            raise RuntimeError("無法進入米遊社首頁")

        for game_name in enabled_games:
            if stop_check and stop_check():
                log("收到停止指令，中止餘下分區")
                break

            state.current_game = game_name
            state.statuses[game_name] = "running"
            log(f"--- 開始處理分區: {game_name} ---")

            try:
                res = checkin_single_game(dev, game_name, log)
            except CaptchaRequiredError as exc:
                state.captcha_required = True
                state.statuses[game_name] = "captcha"
                state.last_error = str(exc)
                log(f"⚠️ [{game_name}] {exc}")
                record_game_result(state.stats, game_name, "captcha", str(exc))
                results.append(CheckinResult(game_name, "captcha", str(exc)))
                # Leave app on captcha screen so user can handle it via Live Screen if enabled
                if send_notify:
                    _notify_if_requested(cfg, results, str(exc), True, log)
                return results
            except Exception as exc:
                res = CheckinResult(game_name, "failed", str(exc))

            results.append(res)
            state.statuses[game_name] = res.status
            if res.status in ("signed", "already_signed"):
                state.last_completed[game_name] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            record_game_result(state.stats, game_name, res.status, res.detail)
            log(f"[{game_name}] {res.status}: {res.detail}")

        # Safely exit app after all partitions finish
        log(f"所有分區處理完成，退出 {package}")
        dev.stop_app(package)
        save_json_dict(
            LAST_RUN_PATH,
            {
                "last_run": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "results": [
                    {"game": r.game, "status": r.status, "detail": r.detail}
                    for r in results
                ],
            },
        )
        if send_notify:
            _notify_if_requested(cfg, results, None, False, log)
        return results
    except Exception as exc:
        state.last_error = str(exc)
        log(f"執行失敗: {exc}")
        if send_notify:
            _notify_if_requested(cfg, results, str(exc), state.captcha_required, log)
        raise
    finally:
        state.current_game = None
        state.running = False
