from collections.abc import Generator

from fastapi import Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.clients.deepseek import DeepSeekClient
from app.config import get_settings
from app.db import get_session
from app.errors import AppError, RATE_LIMITED, STORY_MODEL_NOT_CONFIGURED
from app.services.rate_limit import SlidingWindowRateLimiter
from app.services.story_planner import StoryPlanner


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency wrapper kept separate from the DB factory."""
    yield from get_session()


DEEPSEEK_API_KEY_HEADER = "X-DeepSeek-API-Key"


def resolve_deepseek_api_key(header_value: str | None) -> str:
    """Resolve one request's optional key without persisting or logging it."""
    request_value = header_value if isinstance(header_value, str) else None
    if request_value is not None:
        if len(request_value) > 256 or any(
            ord(character) < 0x20 or ord(character) >= 0x7F
            for character in request_value
        ):
            raise HTTPException(
                status_code=422,
                detail="invalid X-DeepSeek-API-Key header",
            )
        stripped = request_value.strip()
        if stripped:
            return stripped

    settings = get_settings()
    configured = settings.deepseek_api_key
    if configured is None or not configured.get_secret_value().strip():
        raise AppError(
            "story planning service is not configured",
            code=STORY_MODEL_NOT_CONFIGURED,
            status_code=503,
        )
    return configured.get_secret_value()


def _client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers:
        for candidate in request.headers.get("X-Forwarded-For", "").split(","):
            if candidate.strip():
                return candidate.strip()
    return request.client.host if request.client is not None else "unknown"


def _enforce_rate_limit(request: Request, bucket: str, limit: int) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    limiter = getattr(request.app.state, "rate_limiter", None)
    if not isinstance(limiter, SlidingWindowRateLimiter):
        return
    decision = limiter.check(
        bucket,
        _client_ip(request),
        limit=limit,
        window_seconds=settings.rate_limit_window_seconds,
    )
    if not decision.allowed:
        raise AppError(
            "rate limit exceeded",
            code=RATE_LIMITED,
            status_code=429,
            headers={
                "Retry-After": str(decision.retry_after_seconds),
                "Cache-Control": "no-store",
            },
        )


def rate_limit_story_create(request: Request) -> None:
    bucket = (
        "story-preview"
        if request.url.path.endswith("/story-plans/preview")
        else "story-create"
    )
    _enforce_rate_limit(request, bucket, get_settings().rate_limit_story_create)


def rate_limit_narration(request: Request) -> None:
    _enforce_rate_limit(request, "narration", get_settings().rate_limit_narration)


def rate_limit_preset_start(request: Request) -> None:
    _enforce_rate_limit(request, "preset-start", get_settings().rate_limit_preset_start)


def get_story_planner(
    x_deepseek_api_key: str | None = Header(default=None, alias=DEEPSEEK_API_KEY_HEADER),
) -> StoryPlanner:
    settings = get_settings()
    api_key = resolve_deepseek_api_key(x_deepseek_api_key)
    client = DeepSeekClient(
        api_key=api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
        timeout=settings.deepseek_timeout_seconds,
        max_tokens=settings.deepseek_max_tokens,
    )
    return StoryPlanner(
        client,
        max_attempts=settings.story_planning_max_attempts,
        retry_base_seconds=settings.story_planning_retry_base_seconds,
        retry_max_seconds=settings.story_planning_retry_max_seconds,
    )


