import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from src.config import load_config, mask_config, save_config, unmask_secrets
from src.notify import send_test_notification
from src.runner.state import LATEST_SCREENSHOT_PATH
from src.web.runtime import WebRuntime
from src.web.schemas import AppConfigUpdate, LanguageRequest, RunRequest


def create_core_router(rt: WebRuntime, static_dir: Path) -> APIRouter:
    """Create routes for dashboard HTML, status/SSE, task execution, and settings."""
    router = APIRouter()

    @router.get("/")
    def index() -> FileResponse:
        rt.sync_stream_on_connect()
        return FileResponse(static_dir / "index.html")

    @router.get("/api/status")
    def get_status() -> JSONResponse:
        cfg = mask_config(load_config())
        payload = rt.status_payload()
        payload.update(
            {
                "logs": rt.state.logs[-100:],
                "config": cfg,
            }
        )
        return JSONResponse(payload)

    @router.get("/api/stream")
    async def sse_stream() -> StreamingResponse:
        q = rt.broker.subscribe()

        async def event_gen():
            try:
                init_data = rt.status_payload()
                yield f"event: status\ndata: {json.dumps(init_data, ensure_ascii=False)}\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15.0)
                        yield msg
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                rt.broker.unsubscribe(q)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    @router.post("/api/run")
    def start_run(req: RunRequest | None = None) -> JSONResponse:
        if rt.state.running:
            raise HTTPException(status_code=409, detail="Runner is already running")
        games = req.games if req else None
        rt.start_run(games=games)
        return JSONResponse({"started": True, "games": games})

    @router.post("/api/stop")
    def stop_run() -> JSONResponse:
        if not rt.state.running:
            return JSONResponse({"stopped": False, "detail": "Not running"})
        rt.stop()
        return JSONResponse({"stopped": True})

    @router.post("/api/config")
    def update_config(payload: AppConfigUpdate) -> JSONResponse:
        if rt.state.running:
            raise HTTPException(status_code=409, detail="Cannot update config while running")
        existing = load_config()
        validated = payload.model_dump()
        merged = unmask_secrets(validated, existing)
        save_config(merged)
        rt.refresh_web_settings(merged)
        rt.scheduler.apply(merged)
        rt.device.reset()
        rt.broker.publish("status", rt.status_payload())
        return JSONResponse({"ok": True, "config": mask_config(merged)})

    @router.post("/api/language")
    def update_language(req: LanguageRequest) -> JSONResponse:
        cfg = load_config()
        cfg.setdefault("web", {})["language"] = req.language
        save_config(cfg)
        return JSONResponse({"ok": True, "language": req.language})

    @router.post("/api/notify/test")
    def test_notify(payload: AppConfigUpdate | None = None) -> JSONResponse:
        existing = load_config()
        cfg = (
            unmask_secrets(payload.model_dump(), existing)
            if payload is not None
            else existing
        )
        results = send_test_notification(cfg, on_log=rt.log)
        return JSONResponse({"results": results})

    @router.get("/api/screen/latest")
    def latest_screen() -> Response:
        jpeg = rt.device.get_latest_jpeg()
        if jpeg:
            return Response(content=jpeg, media_type="image/jpeg")
        if LATEST_SCREENSHOT_PATH.exists():
            return FileResponse(LATEST_SCREENSHOT_PATH, media_type="image/png")
        raise HTTPException(status_code=404, detail="No screenshot available")

    return router
