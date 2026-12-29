from pathlib import Path

def test_release_files_are_reproducible_and_safe():
    root = Path(__file__).parents[1]
    script = (root / "scripts/verify_m4_e2e.py").read_text(encoding="utf-8")
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    assert "DEEPSEEK_API_KEY" in script and "TestClient" in script
    assert "FROM node:22-alpine AS frontend-build" in dockerfile
    assert "USER scenechoice" in dockerfile
    assert "HEALTHCHECK" in dockerfile
