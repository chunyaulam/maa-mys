import argparse
import copy
import signal
import sys
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from src.config import load_config
from src.notify import send_test_notification
from src.runner.checkin import CheckinResult
from src.runner.device import DeviceSession
from src.runner.orchestrator import run_checkin
from src.runner.state import RunState

MAX_RETRY_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 300  # 5 minutes


class TaskScheduler:
    """Manages APScheduler cron triggers and failed-game retry jobs for maa-mys."""

    def __init__(
        self,
        state: RunState | None = None,
        device: DeviceSession | None = None,
        log_fn: Callable[[str], None] | None = None,
        on_trigger: Callable[[], None] | None = None,
    ) -> None:
        self._state = state or RunState()
        self._log = log_fn or (
            lambda msg: print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)
        )
        self._device = device or DeviceSession(self._log)
        self._on_trigger = on_trigger or self._default_trigger
        self._scheduler = BackgroundScheduler()
        self._retry_count: int = 0
        self._pending_retry_games: list[str] = []
        self._retry_lock = threading.Lock()

    @property
    def retry_count(self) -> int:
        return self._retry_count

    @property
    def pending_retry_games(self) -> list[str]:
        return list(self._pending_retry_games)

    def _default_trigger(self) -> None:
        if self._state.running:
            self._log("排程略過：目前已有簽到任務執行中")
            return
        self.cancel_retry()
        cfg = load_config()
        self._log("排程觸發：開始每日米遊社自動簽到")

        def _worker() -> None:
            try:
                results = run_checkin(
                    cfg=cfg,
                    state=self._state,
                    device=self._device,
                    log_fn=self._log,
                    send_notify=True,
                )
                self.schedule_retry_if_needed(results, cfg)
            except Exception as exc:
                self._log(f"排程執行異常: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def start(self) -> None:
        self._scheduler.start()

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)

    def next_run_time(self) -> str | None:
        job = self._scheduler.get_job("daily_mys")
        if job and job.next_run_time:
            return job.next_run_time.isoformat()
        return None

    def next_retry_time(self) -> str | None:
        job = self._scheduler.get_job("retry_mys")
        if job and job.next_run_time:
            return job.next_run_time.isoformat()
        return None

    def cancel_retry(self) -> None:
        """Remove any pending retry job and reset the retry counter."""
        with self._retry_lock:
            self._retry_count = 0
            self._pending_retry_games = []
            if self._scheduler.get_job("retry_mys") is not None:
                try:
                    self._scheduler.remove_job("retry_mys")
                except Exception:
                    pass

    def _run_retry(
        self,
        failed_games: list[str],
        attempt: int,
        on_complete: Callable[[], None] | None = None,
    ) -> None:
        if self._state.running:
            self._log(f"重試第 {attempt}/{MAX_RETRY_ATTEMPTS} 次延後：目前仍有任務執行中")
            return
        cfg = copy.deepcopy(load_config())
        cfg["checkin"]["games"] = [{"name": g, "enabled": True} for g in failed_games]
        self._log(
            f"開始第 {attempt}/{MAX_RETRY_ATTEMPTS} 次重試失敗分區: {', '.join(failed_games)}"
        )

        def _worker() -> None:
            try:
                results = run_checkin(
                    cfg=cfg,
                    state=self._state,
                    device=self._device,
                    log_fn=self._log,
                    send_notify=True,
                    clear_statuses=False,
                )
                self.schedule_retry_if_needed(results, cfg, on_complete=on_complete)
            except Exception as exc:
                self._log(f"重試執行異常: {exc}")
            finally:
                if on_complete:
                    on_complete()

        threading.Thread(target=_worker, daemon=True).start()

    def schedule_retry_if_needed(
        self,
        results: list[CheckinResult],
        cfg: dict[str, Any],
        on_complete: Callable[[], None] | None = None,
    ) -> list[str]:
        """Schedule a 5-minute single-retry job for failed games (max 3 times)."""
        with self._retry_lock:
            if any(r.status == "captcha" for r in results):
                self._pending_retry_games = []
                self._log("偵測到人機驗證，不排程自動重試")
                return []

            failed_games = [r.game for r in results if r.status == "failed"]
            if not failed_games:
                self._retry_count = 0
                self._pending_retry_games = []
                return []

            if self._retry_count >= MAX_RETRY_ATTEMPTS:
                self._pending_retry_games = []
                self._log(
                    f"分區 ({', '.join(failed_games)}) 已達重試上限 ({MAX_RETRY_ATTEMPTS}/{MAX_RETRY_ATTEMPTS})，停止自動重試"
                )
                return []

            self._retry_count += 1
            attempt = self._retry_count
            self._pending_retry_games = list(failed_games)
            run_at = datetime.now() + timedelta(seconds=RETRY_DELAY_SECONDS)
            tz = str(cfg.get("schedule", {}).get("timezone", "Asia/Hong_Kong")).strip() or "Asia/Hong_Kong"
            try:
                trigger = DateTrigger(run_date=run_at, timezone=tz)
            except Exception:
                trigger = DateTrigger(run_date=run_at)

            self._scheduler.add_job(
                self._run_retry,
                trigger,
                args=[list(failed_games), attempt, on_complete],
                id="retry_mys",
                replace_existing=True,
            )
            self._log(
                f"排程重試：分區 ({', '.join(failed_games)}) 將於 {RETRY_DELAY_SECONDS // 60} 分鐘後單獨重試 (第 {attempt}/{MAX_RETRY_ATTEMPTS} 次)"
            )
            return failed_games

    def apply(self, cfg: dict[str, Any]) -> None:
        """Rebuild the daily cron job from config.yaml schedule settings."""
        if self._scheduler.get_job("daily_mys") is not None:
            self._scheduler.remove_job("daily_mys")
        sched = cfg.get("schedule", {})
        if sched.get("enabled", False):
            cron_expr = str(sched.get("cron", "05 00 * * *")).strip()
            tz = str(sched.get("timezone", "Asia/Hong_Kong")).strip() or "Asia/Hong_Kong"
            try:
                trigger = CronTrigger.from_crontab(cron_expr, timezone=tz)
                self._scheduler.add_job(self._on_trigger, trigger, id="daily_mys")
                next_run = self.next_run_time()
                self._log(
                    f"已啟用排程：cron='{cron_expr}' ({tz})"
                    + (f"，下次執行時間: {next_run}" if next_run else "")
                )
            except Exception as exc:
                self._log(f"無效嘅 cron 表達式 '{cron_expr}': {exc}")
        else:
            self._log("排程已停用")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="maa-mys APScheduler 定時簽到服務")
    parser.add_argument("--run-now", action="store_true", help="立即執行一次簽到並發送通知後退出")
    parser.add_argument("--test-notify", action="store_true", help="發送一次 Telegram / Bark 測試通知後退出")
    args = parser.parse_args(argv)

    cfg = load_config()

    if args.test_notify:
        res = send_test_notification(cfg, on_log=print)
        print("Test notification result:", res)
        return 0

    if args.run_now:
        results = run_checkin(cfg=cfg, send_notify=True)
        has_error = any(r.status in ("failed", "captcha", "not_logged_in") for r in results)
        return 1 if has_error else 0

    scheduler = TaskScheduler()
    scheduler.start()
    scheduler.apply(cfg)

    stop_event = threading.Event()

    def _handle_sig(_signum: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    try:
        while not stop_event.is_set():
            time.sleep(1.0)
    finally:
        scheduler.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
