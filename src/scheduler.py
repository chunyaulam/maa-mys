import argparse
import signal
import sys
import threading
import time
from datetime import datetime
from typing import Any, Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from src.config import load_config
from src.notify import send_test_notification
from src.runner.device import DeviceSession
from src.runner.orchestrator import run_checkin
from src.runner.state import RunState


class TaskScheduler:
    """Manages APScheduler cron triggers for daily maa-mys check-in runs."""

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

    def _default_trigger(self) -> None:
        if self._state.running:
            self._log("排程略過：目前已有簽到任務執行中")
            return
        cfg = load_config()
        self._log("排程觸發：開始每日米遊社自動簽到")

        def _worker() -> None:
            try:
                run_checkin(
                    cfg=cfg,
                    state=self._state,
                    device=self._device,
                    log_fn=self._log,
                    send_notify=True,
                )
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

    def apply(self, cfg: dict[str, Any]) -> None:
        """Rebuild the cron job from config.yaml schedule settings."""
        self._scheduler.remove_all_jobs()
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
