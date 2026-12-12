import asyncio
import copy
import json
import threading
from datetime import datetime
from typing import Any

from src.config import load_config, save_config
from src.runner.device import DeviceSession
from src.runner.orchestrator import run_checkin
from src.runner.state import LAST_RUN_PATH, RunState, load_json_dict
from src.runner.stats import load_stats
from src.scheduler import TaskScheduler
from src.stream import ScrcpyStreamer

VALID_STREAM_MODES = ("auto", "on", "off")


def _resolve_stream_mode(web_cfg: dict[str, Any]) -> str:
    mode = str(web_cfg.get("stream_mode", "")).strip().lower()
    if mode in VALID_STREAM_MODES:
        return mode
    if web_cfg.get("stream_enabled_by_default"):
        return "on"
    return "auto"


class SSEBroker:
    """Thread-safe pub/sub broker pushing status, fps, and log events to SSE clients."""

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
    """Shared runtime state connecting FastAPI, Runner, Scheduler, Streamer, and SSE."""

    def __init__(self) -> None:
        self.broker = SSEBroker()
        self.state = RunState()
        cfg = load_config()
        web = cfg.get("web", {})
        dev = cfg.get("device", {})
        self.stream_mode: str = _resolve_stream_mode(web)
        self.stream_paused: bool = self._compute_stream_paused(running=False)
        self.stream_fps: float = 0.0
        self.auth_token: str = str(web.get("auth_token", "")).strip()
        self._stop_event = threading.Event()
        self._video_clients: int = 0
        self._video_lock = threading.Lock()

        self.device = DeviceSession(self.log)
        self.streamer = ScrcpyStreamer(
            adb_path=str(dev.get("adb_path", "adb")),
            address=str(dev.get("address", "192.168.5.20:5550")),
        )
        self.scheduler = TaskScheduler(
            state=self.state,
            device=self.device,
            log_fn=self.log,
            on_trigger=self._on_scheduled_trigger,
        )
        self._restore_persisted_state()

    def _compute_stream_paused(self, running: bool | None = None) -> bool:
        is_running = self.state.running if running is None else running
        if self.stream_mode == "off":
            return True
        if self.stream_mode == "on":
            return False
        # auto: open while running; closed when idle
        return not is_running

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
        web = cfg.get("web", {})
        dev = cfg.get("device", {})
        self.auth_token = str(web.get("auth_token", "")).strip()
        self.stream_mode = _resolve_stream_mode(web)
        self.stream_paused = self._compute_stream_paused()
        if self.stream_paused:
            self.streamer.stop()
            self.stream_fps = 0.0
        self.streamer.update_target(
            str(dev.get("adb_path", "adb")),
            str(dev.get("address", "192.168.5.20:5550")),
        )

    def status_payload(self) -> dict[str, Any]:
        w, h = self.device.get_resolution()
        return {
            "running": self.state.running,
            "current_game": self.state.current_game,
            "statuses": dict(self.state.statuses),
            "last_completed": dict(self.state.last_completed),
            "stats": dict(self.state.stats),
            "last_error": self.state.last_error,
            "captcha_required": self.state.captcha_required,
            "next_run": self.scheduler.next_run_time(),
            "next_retry": self.scheduler.next_retry_time(),
            "retry_count": self.scheduler.retry_count,
            "pending_retry_games": self.scheduler.pending_retry_games,
            "stream_mode": self.stream_mode,
            "stream_paused": self.stream_paused,
            "stream_fps": self.stream_fps,
            "resolution": {"width": w, "height": h},
        }

    def set_stream_mode(self, mode: str, persist: bool = True) -> tuple[str, bool]:
        if mode not in VALID_STREAM_MODES:
            raise ValueError(f"Invalid stream mode: {mode}")
        self.stream_mode = mode
        self.stream_paused = self._compute_stream_paused()
        if self.stream_paused:
            self.streamer.stop()
            self.stream_fps = 0.0
        if persist:
            try:
                cfg = load_config()
                cfg.setdefault("web", {})["stream_mode"] = mode
                save_config(cfg)
            except Exception:
                pass
        self.broker.publish("status", self.status_payload())
        return self.stream_mode, self.stream_paused

    def set_stream_paused(self, paused: bool | None = None) -> bool:
        target_paused = (not self.stream_paused) if paused is None else paused
        mode = "off" if target_paused else "on"
        _, result_paused = self.set_stream_mode(mode, persist=False)
        return result_paused

    def sync_stream_on_connect(self) -> None:
        """Align stream_paused with stream_mode when a browser loads/refreshes the page."""
        desired = self._compute_stream_paused()
        if self.stream_paused != desired:
            self.stream_paused = desired
            if self.stream_paused:
                self.streamer.stop()
                self.stream_fps = 0.0
            self.broker.publish("status", self.status_payload())

    def set_fps(self, fps: float, broadcast: bool = True) -> None:
        self.stream_fps = fps
        if broadcast:
            self.broker.publish("fps", {"stream_fps": fps})

    def enter_video_client(self) -> None:
        with self._video_lock:
            self._video_clients += 1

    def leave_video_client(self) -> None:
        with self._video_lock:
            self._video_clients = max(0, self._video_clients - 1)
            if self._video_clients == 0:
                # Always stop decoder when no webpage is connected
                self.streamer.stop()
                self.stream_paused = self._compute_stream_paused()
        self.set_fps(0.0, broadcast=True)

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

        self.scheduler.cancel_retry()
        self._stop_event.clear()
        self.state.running = True
        self.stream_paused = self._compute_stream_paused(running=True)
        if self.stream_paused:
            self.streamer.stop()
            self.stream_fps = 0.0
        self.broker.publish("status", self.status_payload())

        def _worker() -> None:
            try:
                results = run_checkin(
                    cfg=cfg,
                    state=self.state,
                    device=self.device,
                    log_fn=self.log,
                    stop_check=self._stop_event.is_set,
                    send_notify=True,
                    clear_statuses=(games is None),
                )
                if not self._stop_event.is_set():
                    self.scheduler.schedule_retry_if_needed(
                        results,
                        cfg,
                        on_complete=lambda: self.broker.publish("status", self.status_payload()),
                    )
            except Exception as exc:
                self.log(f"執行異常: {exc}")
            finally:
                self.stream_paused = self._compute_stream_paused(running=False)
                if self.stream_paused:
                    self.streamer.stop()
                    self.stream_fps = 0.0
                self.broker.publish("status", self.status_payload())

        threading.Thread(target=_worker, daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()
        self.scheduler.cancel_retry()
        self.log("已送出停止指令，將於當前分區處理後中止")
