"""Production safety contracts for rate limits, proxy identity, and BYOK."""

from __future__ import annotations

from collections.abc import Generator
import json as json_module

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.dependencies import get_db_session, get_story_planner
from app.main import create_app
from app.models import Base
from app.services.rate_limit import SlidingWindowRateLimiter
from tests.blueprint_factory import valid_blueprint_data


class FakePlanner:
    async def plan(self, inspiration: str, episode_count: int):
        from app.schemas.story_blueprint import StoryBlueprint
        from app.services.story_planner import PlanningResult
        return PlanningResult(
            blueprint=StoryBlueprint.model_validate(valid_blueprint_data(episode_count)),
            attempts=1, model="fake", prompt_tokens=0, completion_tokens=0, duration_ms=0,
        )


@pytest.fixture
def session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def _app(monkeypatch, session_factory, *, rate_limit_enabled=True):
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", str(rate_limit_enabled).lower())
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_STORY_CREATE", "1")
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_NARRATION", "1")
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_PRESET_START", "1")
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_story_planner] = lambda: FakePlanner()
    return app


def test_rate_limiter_sliding_window_and_retry_after() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(lambda: now[0])
    assert limiter.check("x", "client", limit=2, window_seconds=10).allowed
    assert limiter.check("x", "client", limit=2, window_seconds=10).allowed
    blocked = limiter.check("x", "client", limit=2, window_seconds=10)
    assert blocked.allowed is False and blocked.retry_after_seconds == 10
    now[0] = 110.0
    assert limiter.check("x", "client", limit=2, window_seconds=10).allowed


def test_rate_limit_covers_create_preview_narration_and_preset(monkeypatch, session_factory) -> None:
    app = _app(monkeypatch, session_factory)
    with TestClient(app) as client:
        payload = {"inspiration": "一个足够长的故事灵感", "episode_count": 3}
        assert client.post("/api/stories", json=payload).status_code == 201
        assert client.post("/api/stories", json=payload).json()["code"] == 42901

    app = _app(monkeypatch, session_factory)
    with TestClient(app) as client:
        assert client.post("/api/story-plans/preview", json=payload).status_code == 200
        assert client.post("/api/story-plans/preview", json=payload).status_code == 429

    app = _app(monkeypatch, session_factory)
    with TestClient(app) as client:
        assert client.post("/api/stories/missing/narrations/1").status_code == 503
        blocked_narration = client.post("/api/stories/missing/narrations/1")
        assert blocked_narration.status_code == 429

    app = _app(monkeypatch, session_factory)
    with TestClient(app) as client:
        assert client.post("/api/stories/presets/midnight_echo/start").status_code == 201
        blocked_preset = client.post("/api/stories/presets/midnight_echo/start")
        assert blocked_preset.status_code == 429
    for response in (blocked_narration, blocked_preset):
        assert response.json()["code"] == 42901
        assert int(response.headers["Retry-After"]) >= 1
        assert response.headers["Cache-Control"] == "no-store"


def test_rate_limit_disabled_and_app_instances_are_isolated(monkeypatch, session_factory) -> None:
    app_one = _app(monkeypatch, session_factory)
    with TestClient(app_one) as first:
        assert first.post("/api/stories/missing/narrations/1").status_code == 503
        assert first.post("/api/stories/missing/narrations/1").status_code == 429
    app_two = _app(monkeypatch, session_factory)
    with TestClient(app_two) as second:
        assert second.post("/api/stories/missing/narrations/1").status_code == 503
    disabled = _app(monkeypatch, session_factory, rate_limit_enabled=False)
    with TestClient(disabled) as client:
        assert client.post("/api/stories/missing/narrations/1").status_code == 503
        assert client.post("/api/stories/missing/narrations/1").status_code == 503


def test_proxy_header_trust_controls_rate_limit_identity(monkeypatch, session_factory) -> None:
    app = _app(monkeypatch, session_factory)
    with TestClient(app) as client:
        client.post("/api/stories/missing/narrations/1", headers={"X-Forwarded-For": "10.0.0.1"})
        blocked = client.post("/api/stories/missing/narrations/1", headers={"X-Forwarded-For": "10.0.0.2"})
        assert blocked.status_code == 429
    monkeypatch.setenv("SCENECHOICE_TRUST_PROXY_HEADERS", "true")
    trusted = _app(monkeypatch, session_factory)
    with TestClient(trusted) as client:
        client.post("/api/stories/missing/narrations/1", headers={"X-Forwarded-For": "10.0.0.1"})
        assert client.post("/api/stories/missing/narrations/1", headers={"X-Forwarded-For": "10.0.0.2"}).status_code == 503


def test_byok_preview_uses_request_key_without_mutating_settings(monkeypatch) -> None:
    monkeypatch.delenv("SCENECHOICE_DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    captured: dict[str, str] = {}

    async def fake_post(self, url, *, headers, json):
        captured["authorization"] = headers["Authorization"]
        return httpx.Response(200, json={"model": "fake", "choices": [{"message": {"content": json_module.dumps(valid_blueprint_data(), ensure_ascii=False)}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    with TestClient(create_app()) as client:
        response = client.post("/api/story-plans/preview", json={"inspiration": "一个足够长的故事灵感", "episode_count": 3}, headers={"X-DeepSeek-API-Key": "request-key"})
    assert response.status_code == 200
    assert captured["authorization"] == "Bearer request-key"
    assert get_settings().deepseek_api_key is None


def test_byok_narration_dependency_uses_request_key_without_mutating_settings(monkeypatch) -> None:
    monkeypatch.delenv("SCENECHOICE_DEEPSEEK_API_KEY", raising=False)
    get_settings.cache_clear()
    from app.api.narrations import get_narration_client

    client = get_narration_client("narration-request-key")
    assert client.api_key == "narration-request-key"
    assert get_settings().deepseek_api_key is None


@pytest.mark.parametrize("bad_key", ["bad\nkey", "bad\rkey", "x" * 257])
def test_invalid_byok_is_rejected_without_echo(monkeypatch, bad_key: str) -> None:
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.post("/api/story-plans/preview", json={"inspiration": "一个足够长的故事灵感", "episode_count": 3}, headers={"X-DeepSeek-API-Key": bad_key})
    assert response.status_code == 422
    assert bad_key not in response.text


@pytest.mark.parametrize("bad_key", ["\r\n", "\t", " " * 260 + "k"])
def test_raw_control_or_leading_whitespace_overlength_byok_is_rejected(
    monkeypatch, bad_key: str
) -> None:
    monkeypatch.setenv("SCENECHOICE_DEEPSEEK_API_KEY", "server-key-that-must-not-be-used")
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/story-plans/preview",
            json={"inspiration": "一个足够长的故事灵感", "episode_count": 3},
            headers={"X-DeepSeek-API-Key": bad_key},
        )
    assert response.status_code == 422
    assert bad_key not in response.text


def test_story_create_rate_limit_runs_before_missing_key(monkeypatch, session_factory) -> None:
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_STORY_CREATE", "1")
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", "true")
    monkeypatch.delenv("SCENECHOICE_DEEPSEEK_API_KEY", raising=False)
    get_settings.cache_clear()
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    with TestClient(app) as client:
        payload = {"inspiration": "一个足够长的故事灵感", "episode_count": 3}
        assert client.post("/api/stories", json=payload).status_code == 503
        limited = client.post("/api/stories", json=payload)
    assert limited.status_code == 429
    assert limited.json()["code"] == 42901


def test_non_ascii_byok_is_rejected_without_echo() -> None:
    from fastapi import HTTPException
    from app.dependencies import resolve_deepseek_api_key

    with pytest.raises(HTTPException) as caught:
        resolve_deepseek_api_key("é-key")
    assert caught.value.status_code == 422
    assert "é-key" not in str(caught.value.detail)


def test_byok_header_is_allowed_by_cors_preflight(monkeypatch) -> None:
    monkeypatch.setenv("SCENECHOICE_RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.options("/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "X-DeepSeek-API-Key"})
    assert response.status_code == 200
    assert "X-DeepSeek-API-Key" in response.headers["Access-Control-Allow-Headers"]
