import mimetypes
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

from app.api.narrations import router as narrations_router
from app.api.play import router as play_router
from app.api.stories import router as stories_router
from app.api.story_plans import router as story_plans_router
from app.config import get_settings
from app.errors import AppError
from app.exception_handlers import (
    handle_app_error,
    handle_http_error,
    handle_validation_error,
)
from app.middleware import add_request_context
from app.schemas.response import ApiResponse
from app.services.rate_limit import SlidingWindowRateLimiter


DEFAULT_FRONTEND_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

# Explicit MIME types for built SPA assets so Windows registry overrides
# (such as serving .js as text/plain) never break ES module loading.
_ASSET_MEDIA_TYPES: dict[str, str] = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".map": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}

_APP_UNAVAILABLE_HTML = """<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>幕择 SceneChoice — 前端尚未构建</title>
  </head>
  <body>
    <h1>新版前端尚未构建（503 Service Unavailable）</h1>
    <p>未找到前端构建产物 <code>frontend/dist/index.html</code>。</p>
    <p>请在 <code>frontend/</code> 目录执行 <code>npm install &amp;&amp; npm run build</code> 后重试，或先访问旧版单页界面 <a href="/ui">/ui</a>。</p>
  </body>
</html>
"""


def _is_safe_asset_path(asset_path: str) -> tuple[str, ...] | None:
    for candidate in (asset_path, unquote(asset_path)):
        if not candidate or "\x00" in candidate or "\\" in candidate:
            return None
        for part in PurePosixPath(candidate).parts:
            if part in ("", ".", "..", "/") or ":" in part:
                return None
    parts = PurePosixPath(asset_path).parts
    return parts


def _resolve_asset_file(assets_dir: Path, parts: tuple[str, ...]) -> Path | None:
    try:
        assets_root = assets_dir.resolve()
        candidate = (assets_root / Path(*parts)).resolve()
    except OSError:
        return None
    if candidate == assets_root or not candidate.is_relative_to(assets_root):
        return None
    if not candidate.is_file():
        return None
    return candidate


def _guess_asset_media_type(file_path: Path) -> str | None:
    explicit = _ASSET_MEDIA_TYPES.get(file_path.suffix.lower())
    if explicit is not None:
        return explicit
    guessed, _ = mimetypes.guess_type(file_path.name)
    return guessed


def create_app(frontend_dist_dir: Path | None = None) -> FastAPI:
    settings = get_settings()
    application = FastAPI(title=settings.app_name, debug=settings.debug)
    application.state.rate_limiter = SlidingWindowRateLimiter()

    application.middleware("http")(add_request_context)
    origins = settings.cors_origin_list()
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=[
                "Content-Type",
                "Idempotency-Key",
                "X-Request-Id",
                "X-DeepSeek-API-Key",
            ],
            expose_headers=["X-Request-Id"],
        )
    application.add_exception_handler(AppError, handle_app_error)
    application.add_exception_handler(HTTPException, handle_http_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)
    application.include_router(story_plans_router)
    application.include_router(stories_router)
    application.include_router(play_router)
    application.include_router(narrations_router)

    @application.get("/health", response_model=ApiResponse)
    def health() -> ApiResponse:
        return ApiResponse.ok({"status": "ok"})

    # Minimal frontend (M3). Served from the package so it ships with the app:
    # no node build step, no separate static host, one file to read.
    index = Path(__file__).resolve().parent / "static" / "index.html"

    @application.get("/ui", include_in_schema=False)
    def ui() -> FileResponse:
        return FileResponse(index, media_type="text/html; charset=utf-8")

    @application.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/ui")

    @application.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(
            content='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0f1115"/><path d="M8 23 16 6l8 17-8-4-8 4Z" fill="#f3c969"/></svg>',
            status_code=200,
            media_type="image/svg+xml",
        )

    # Mobile portrait Vue frontend (M4). Served from frontend/dist when built;
    # gracefully degrades to 503 without breaking startup or legacy /ui.
    dist_dir = (
        Path(frontend_dist_dir)
        if frontend_dist_dir is not None
        else DEFAULT_FRONTEND_DIST_DIR
    )
    app_index = dist_dir / "index.html"
    app_assets_dir = dist_dir / "assets"

    def _serve_spa_index() -> Response:
        if not app_index.is_file():
            return HTMLResponse(
                content=_APP_UNAVAILABLE_HTML,
                status_code=503,
            )
        return FileResponse(app_index, media_type="text/html; charset=utf-8")

    @application.get("/app", include_in_schema=False)
    @application.get("/app/", include_in_schema=False)
    def spa_index() -> Response:
        return _serve_spa_index()

    @application.get("/app/assets/{asset_path:path}", include_in_schema=False)
    def spa_asset(asset_path: str) -> FileResponse:
        parts = _is_safe_asset_path(asset_path)
        if parts is None:
            raise HTTPException(status_code=404, detail="asset not found")
        if not app_assets_dir.is_dir():
            raise HTTPException(
                status_code=503,
                detail="frontend/dist is missing; run npm run build in frontend/ or use /ui",
            )
        target = _resolve_asset_file(app_assets_dir, parts)
        if target is None:
            raise HTTPException(status_code=404, detail="asset not found")
        return FileResponse(target, media_type=_guess_asset_media_type(target))

    return application


app = create_app()
