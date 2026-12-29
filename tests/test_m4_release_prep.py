from __future__ import annotations

import json
import re
import subprocess
import sys
import os
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_release_files_are_reproducible_and_safe():
    """Keep the parent commit's release guard while updating the stage name."""
    root = Path(__file__).parents[1]
    script = (root / "scripts/verify_m4_e2e.py").read_text(encoding="utf-8")
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    assert "DEEPSEEK_API_KEY" in script and "TestClient" in script
    # The implementation renamed the builder stage to the task's required
    # frontend-builder contract; this is the only changed expectation.
    assert "FROM node:22-alpine AS frontend-builder" in dockerfile
    assert "USER scenechoice" in dockerfile
    assert "HEALTHCHECK" in dockerfile


def test_verifier_accepts_custom_dist_and_checks_http_contract(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (assets / "app.js").write_text("console.log('fixture')", encoding="utf-8")
    (assets / "app.css").write_text("body { color: black; }", encoding="utf-8")
    (dist / "index.html").write_text(
        '<script type="module" src="/app/assets/app.js"></script>'
        '<link rel="stylesheet" href="/app/assets/app.css">',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "scripts/verify_m4_e2e.py",
            "--skip-browser",
            "--dist-dir",
            str(dist),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path)},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "/app/assets" in result.stdout
    assert "/ui + /health" in result.stdout
    assert not list(tmp_path.glob("scenechoice-m4-*"))


def test_verifier_rejects_a_missing_referenced_asset(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        '<script type="module" src="/app/assets/missing.js"></script>',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "scripts/verify_m4_e2e.py",
            "--skip-browser",
            "--dist-dir",
            str(dist),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path)},
    )

    assert result.returncode != 0
    assert "missing referenced asset" in result.stderr
    assert not list(tmp_path.glob("scenechoice-m4-*"))


def test_verifier_exposes_the_three_reproducible_cli_controls() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/verify_m4_e2e.py", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert re.search(r"--dist-dir\b", result.stdout)
    assert re.search(r"--skip-browser\b", result.stdout)
    assert re.search(r"--port\b", result.stdout)


def test_dockerfile_has_a_non_root_two_stage_runtime_contract() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"FROM node:22-alpine AS frontend-builder", dockerfile)
    assert "COPY --from=frontend-builder /src/frontend/dist ./frontend/dist" in dockerfile
    assert re.search(r"^USER\s+scenechoice\s*$", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile and "timeout=3" in dockerfile
    assert "python -m alembic upgrade head && python -m uvicorn app.main:app" in dockerfile
    assert "DEEPSEEK_API_KEY" not in dockerfile


def test_readme_documents_m4_entrypoints_and_release_commands() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "`/app`",
        "`/ui`",
        "npm run typecheck",
        "npm run build",
        "scripts/verify_m4_e2e.py --skip-browser",
        "docker build",
    ):
        assert needle in readme


def test_feature_list_is_valid_utf8_json_without_garbled_evidence() -> None:
    feature_list = ROOT / "docs/harness/feature_list.json"
    payload = json.loads(feature_list.read_text(encoding="utf-8"))
    assert isinstance(payload.get("features"), list)
    serialized = feature_list.read_text(encoding="utf-8")
    assert "??" not in serialized
