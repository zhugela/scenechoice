"""CORS allowlist and middleware-order regression tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


def _client_with_origins(monkeypatch: pytest.MonkeyPatch, value: str | None) -> TestClient:
    if value is None:
        monkeypatch.delenv("SCENECHOICE_CORS_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("SCENECHOICE_CORS_ORIGINS", value)
    get_settings.cache_clear()
    return TestClient(create_app())


def test_default_origins_allow_preflight_health_and_post_error(monkeypatch) -> None:
    with _client_with_origins(monkeypatch, None) as client:
        origin = "http://localhost:5173"
        preflight = client.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": (
                    "Content-Type, Idempotency-Key, X-Request-Id"
                ),
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["Access-Control-Allow-Origin"] == origin
        assert "POST" in preflight.headers["Access-Control-Allow-Methods"]
        assert "Idempotency-Key" in preflight.headers["Access-Control-Allow-Headers"]
        assert "Access-Control-Allow-Credentials" not in preflight.headers

        health = client.get("/health", headers={"Origin": origin})
        assert health.status_code == 200
        assert health.headers["Access-Control-Allow-Origin"] == origin
        assert "x-request-id" in health.headers["Access-Control-Expose-Headers"].lower()
        assert health.headers.get("Access-Control-Allow-Credentials") != "true"

        post = client.post(
            "/api/stories/missing/narrations/1", headers={"Origin": origin}
        )
        assert post.status_code == 503
        assert post.json()["code"] == 50301
        assert post.headers["Access-Control-Allow-Origin"] == origin
        assert post.headers["Cache-Control"] == "no-store"
        assert post.headers["X-Request-ID"]


def test_second_default_origin_is_allowed(monkeypatch) -> None:
    with _client_with_origins(monkeypatch, None) as client:
        response = client.get(
            "/health", headers={"Origin": "http://127.0.0.1:5173"}
        )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"


def test_production_origins_are_normalized_and_replace_defaults(monkeypatch) -> None:
    with _client_with_origins(
        monkeypatch,
        " https://web.scenechoice.example/ , https://admin.scenechoice.example, "
        "https://web.scenechoice.example/ ",
    ) as client:
        assert get_settings().cors_origin_list() == [
            "https://web.scenechoice.example",
            "https://admin.scenechoice.example",
        ]
        web = client.get(
            "/health", headers={"Origin": "https://web.scenechoice.example"}
        )
        localhost = client.get(
            "/health", headers={"Origin": "http://localhost:5173"}
        )

    assert web.headers["Access-Control-Allow-Origin"] == "https://web.scenechoice.example"
    assert "Access-Control-Allow-Origin" not in localhost.headers


def test_unapproved_origin_is_not_reflected(monkeypatch) -> None:
    with _client_with_origins(monkeypatch, None) as client:
        origin = "https://evil.example"
        preflight = client.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        health = client.get("/health", headers={"Origin": origin})

    assert "Access-Control-Allow-Origin" not in preflight.headers
    assert "Access-Control-Allow-Origin" not in health.headers


def test_empty_origins_disable_cors(monkeypatch) -> None:
    with _client_with_origins(monkeypatch, "") as client:
        response = client.get(
            "/health", headers={"Origin": "http://localhost:5173"}
        )
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize("value", ["*", "https://good.example, *"])
def test_wildcard_origins_are_rejected(monkeypatch, value: str) -> None:
    monkeypatch.setenv("SCENECHOICE_CORS_ORIGINS", value)
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="does not support"):
        get_settings()


def test_put_method_not_allowed_keeps_request_context_and_cors_headers(monkeypatch) -> None:
    with _client_with_origins(monkeypatch, None) as client:
        response = client.put(
            "/api/stories/missing/narrations/1",
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 405
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]
