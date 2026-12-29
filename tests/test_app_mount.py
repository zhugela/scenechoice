"""Tests for mounting the M4 built Vue frontend at /app.

Covers:
- Normal path: /app, /app/, /app/assets/*.js, /app/assets/*.css, and zero regression
  on legacy /ui, /, and /health.
- Failure paths: missing frontend/dist, dist without index.html, and missing assets.
- Security paths: raw and URL-encoded directory traversal attempts must return 404
  and never disclose repository files.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def _make_fake_dist(root: Path) -> Path:
    dist_dir = root / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><head>'
        '<script type="module" src="/app/assets/app.js"></script>'
        '<link rel="stylesheet" href="/app/assets/app.css">'
        "</head><body><div id=\"app\"></div></body></html>",
        encoding="utf-8",
    )
    (assets_dir / "app.js").write_text("console.log('scenechoice-app');", encoding="utf-8")
    (assets_dir / "app.css").write_text("body { color: #111; }", encoding="utf-8")
    return dist_dir


@pytest.mark.parametrize("path", ["/app", "/app/"])
def test_app_index_serves_built_html_when_dist_exists(tmp_path: Path, path: str) -> None:
    dist_dir = _make_fake_dist(tmp_path)

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "/app/assets/app.js" in response.text
    assert "/app/assets/app.css" in response.text


def test_app_assets_serve_js_and_css_with_expected_media_types(tmp_path: Path) -> None:
    dist_dir = _make_fake_dist(tmp_path)

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        js_response = client.get("/app/assets/app.js")
        css_response = client.get("/app/assets/app.css")

    assert js_response.status_code == 200
    assert "javascript" in js_response.headers["content-type"]
    assert "scenechoice-app" in js_response.text

    assert css_response.status_code == 200
    assert css_response.headers["content-type"].startswith("text/css")
    assert "body { color: #111; }" in css_response.text


def test_legacy_routes_remain_unchanged_with_app_mount(tmp_path: Path) -> None:
    dist_dir = _make_fake_dist(tmp_path)

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        health = client.get("/health")
        ui = client.get("/ui")
        root = client.get("/", follow_redirects=False)

    assert health.status_code == 200
    assert health.json()["data"]["status"] == "ok"
    assert ui.status_code == 200
    assert ui.headers["content-type"].startswith("text/html")
    assert root.status_code in (302, 307)
    assert root.headers["location"] == "/ui"


@pytest.mark.parametrize("path", ["/app", "/app/"])
def test_missing_dist_degrades_gracefully_to_503_without_crashing_startup(
    tmp_path: Path, path: str
) -> None:
    missing_dist = tmp_path / "nonexistent-dist"

    with TestClient(create_app(frontend_dist_dir=missing_dist)) as client:
        app_response = client.get(path)
        asset_response = client.get("/app/assets/app.js")
        ui_response = client.get("/ui")
        health_response = client.get("/health")

    assert app_response.status_code == 503
    assert "frontend/dist" in app_response.text or "npm run build" in app_response.text
    assert "/ui" in app_response.text
    assert str(missing_dist) not in app_response.text

    assert asset_response.status_code in (404, 503)
    assert asset_response.status_code == 503
    assert str(missing_dist) not in asset_response.text
    assert ui_response.status_code == 200
    assert health_response.status_code == 200


@pytest.mark.parametrize("path", ["/app", "/app/"])
def test_dist_without_index_html_returns_503(tmp_path: Path, path: str) -> None:
    empty_dist = tmp_path / "dist"
    empty_dist.mkdir()

    with TestClient(create_app(frontend_dist_dir=empty_dist)) as client:
        response = client.get(path)

    assert response.status_code == 503
    assert "frontend/dist" in response.text or "npm run build" in response.text
    assert "/ui" in response.text


def test_missing_asset_returns_404(tmp_path: Path) -> None:
    dist_dir = _make_fake_dist(tmp_path)

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        response = client.get("/app/assets/missing.js")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "malicious_path",
    [
        "/app/assets/../../app/main.py",
        "/app/assets/%2e%2e/%2e%2e/app/main.py",
        "/app/assets/..%5c..%5capp%5cmain.py",
        "/app/assets/%2e%2e/index.html",
        "/app/assets/",
    ],
)
def test_asset_path_traversal_is_blocked_with_404(
    tmp_path: Path, malicious_path: str
) -> None:
    dist_dir = _make_fake_dist(tmp_path)
    # Place a sibling file outside assets/ to verify even local parent traversal fails.
    (tmp_path / "outside.txt").write_text("TOP_SECRET_MARKER", encoding="utf-8")

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        response = client.get(malicious_path)
        parent_probe = client.get("/app/assets/%2e%2e/%2e%2e/outside.txt")

    assert response.status_code == 404
    assert "create_app" not in response.text
    assert "FastAPI" not in response.text
    assert '<div id="app">' not in response.text

    assert parent_probe.status_code == 404
    assert "TOP_SECRET_MARKER" not in parent_probe.text


def test_favicon_is_available_and_root_redirect_is_preserved(tmp_path: Path) -> None:
    dist_dir = _make_fake_dist(tmp_path)

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        favicon = client.get("/favicon.ico")
        root = client.get("/", follow_redirects=False)

    assert favicon.status_code in (200, 204)
    if favicon.status_code == 200:
        assert "image/svg+xml" in favicon.headers["content-type"]
        assert "<svg" in favicon.text
    assert root.status_code in (302, 307)
    assert root.headers["location"] == "/ui"


def test_asset_double_encoded_traversal_is_blocked_with_404(tmp_path: Path) -> None:
    dist_dir = _make_fake_dist(tmp_path)
    (tmp_path / "outside.txt").write_text("TOP_SECRET_MARKER", encoding="utf-8")

    with TestClient(create_app(frontend_dist_dir=dist_dir)) as client:
        app_probe = client.get("/app/assets/%252e%252e/%252e%252e/app/main.py")
        outside_probe = client.get("/app/assets/%252e%252e/%252e%252e/outside.txt")

    for response in (app_probe, outside_probe):
        assert response.status_code == 404
        assert "create_app" not in response.text
        assert "TOP_SECRET_MARKER" not in response.text


def test_missing_dist_asset_503_contract_is_controlled_json(tmp_path: Path) -> None:
    missing_dist = tmp_path / "missing-dist"

    with TestClient(create_app(frontend_dist_dir=missing_dist)) as client:
        response = client.get("/app/assets/app.js")

    assert response.status_code == 503
    payload = response.json()
    assert payload["code"] == 503
    assert payload["message"]
    assert str(missing_dist) not in response.text
    assert "Traceback" not in response.text
