import asyncio
import copy
import json
import threading
from datetime import datetime
from typing import Any

from src.config import load_config
from src.runner.device import DeviceSession
from src.runner.orchestrator import run_checkin
from src.runner.state import LAST_RUN_PATH, RunState, load_json_dict
from src.runner.stats import load_stats
from src.scheduler import TaskScheduler


class SSEBroker:
    """Thread-safe pub/sub broker pushing status and log events to SSE clients."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue[str]] = set()
        self._lock = threading.Lock()

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        with self._lock:
            self._queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[str]) -> None:
        with self._lock:
            self._queues.discard(q)

    def publish(self, event: str, data: Any) -> None:
        payload = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        with self._lock:
            queues = list(self._queues)
        if not queues or self._loop is None:
            return
        for q in queues:
            def _put(target_q: asyncio.Queue[str] = q) -> None:
                if target_q.full():
                    try:
                        target_q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                target_q.put_nowait(payload)

            try:
                self._loop.call_soon_threadsafe(_put)
            except RuntimeError:
                pass


class WebRuntime:
    """Shared runtime state connecting FastAPI, Runner, Scheduler, and SSE."""

    def __init__(self) -> None:
        self.broker = SSEBroker()
        self.state = RunState()
        self.auth_token: str = ""
        self._stop_event = threading.Event()
        self.device = DeviceSession(self.log)
        self.scheduler = TaskScheduler(
            state=self.state,
            device=self.device,
            log_fn=self.log,
            on_trigger=self._on_scheduled_trigger,
        )
        self._restore_persisted_state()

    def _restore_persisted_state(self) -> None:
        self.state.stats = load_stats()
        last_run = load_json_dict(LAST_RUN_PATH)
        for item in last_run.get("results", []):
            game = item.get("game")
            status = item.get("status")
            if game and status:
                self.state.statuses[game] = status
        for game, info in self.state.stats.get("games", {}).items():
            if info.get("status") in ("signed", "already_signed") and info.get("updated_at"):
                self.state.last_completed[game] = info["updated_at"]

    def log(self, msg: str) -> None:
        line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        self.state.logs.append(line)
        if len(self.state.logs) > 300:
            self.state.logs = self.state.logs[-300:]
        self.broker.publish("log", {"line": line})
        self.broker.publish("status", self.status_payload())

    def refresh_web_settings(self, cfg: dict[str, Any]) -> None:
        self.auth_token = str(cfg.get("web", {}).get("auth_token", "")).strip()

    def status_payload(self) -> dict[str, Any]:
        return {
            "running": self.state.running,
            "current_game": self.state.current_game,
            "statuses": dict(self.state.statuses),
            "last_completed": dict(self.state.last_completed),
            "stats": dict(self.state.stats),
            "last_error": self.state.last_error,
            "captcha_required": self.state.captcha_required,
            "next_run": self.scheduler.next_run_time(),
        }

    def _on_scheduled_trigger(self) -> None:
        if self.state.running:
            self.log("排程略過：目前已有簽到任務執行中")
            return
        self.start_run()

    def start_run(self, games: list[str] | None = None) -> None:
        if self.state.running:
            raise RuntimeError("Runner is already running")
        cfg = copy.deepcopy(load_config())
        if games is not None:
            cfg["checkin"]["games"] = [{"name": g, "enabled": True} for g in games]

        self._stop_event.clear()
        self.state.running = True
        self.broker.publish("status", self.status_payload())

        def _worker() -> None:
            try:
                run_checkin(
                    cfg=cfg,
                    state=self.state,
                    device=self.device,
                    log_fn=self.log,
                    stop_check=self._stop_event.is_set,
                    send_notify=True,
                )
            except Exception as exc:
                self.log(f"執行異常: {exc}")
            finally:
                self.broker.publish("status", self.status_payload())

        threading.Thread(target=_worker, daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()
        self.log("已送出停止指令，將於當前分區處理後中止")
