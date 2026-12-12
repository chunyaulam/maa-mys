import asyncio
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.config import PROJECT_ROOT, load_config
from src.web.routes_core import create_core_router
from src.web.routes_media import create_media_router
from src.web.runtime import WebRuntime

STATIC_DIR = PROJECT_ROOT / "static"


def _extract_request_token(request: Request) -> str:
    auth_hdr = request.headers.get("authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    api_key = request.headers.get("x-api-key", "").strip()
    if api_key:
        return api_key
    return request.query_params.get("token", "").strip()


def create_app() -> FastAPI:
    """Build and configure the maa-mys FastAPI application instance."""
    runtime = WebRuntime()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        runtime.broker.set_loop(asyncio.get_running_loop())
        cfg = load_config()
        runtime.refresh_web_settings(cfg)
        runtime.scheduler.start()
        runtime.scheduler.apply(cfg)
        try:
            yield
        finally:
            runtime.streamer.stop()
            runtime.scheduler.shutdown()

    fastapi_app = FastAPI(title="maa-mys Dashboard", lifespan=lifespan)
    fastapi_app.state.runtime = runtime

    @fastapi_app.middleware("http")
    async def optional_api_auth(request: Request, call_next):
        expected = runtime.auth_token
        if expected and request.url.path.startswith("/api/"):
            supplied = _extract_request_token(request)
            if not supplied or not secrets.compare_digest(supplied, expected):
                return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith(("/static/js/", "/static/css/")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    if STATIC_DIR.exists():
        fastapi_app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    fastapi_app.include_router(create_core_router(runtime, STATIC_DIR))
    fastapi_app.include_router(create_media_router(runtime))
    return fastapi_app


app = create_app()


def main() -> None:
    """Start the FastAPI dashboard via Uvicorn."""
    import uvicorn

    cfg = load_config()
    web = cfg.get("web", {})
    uvicorn.run(
        "src.web:app",
        host=web.get("host", "0.0.0.0"),
        port=int(web.get("port", 18331)),
        reload=False,
    )
