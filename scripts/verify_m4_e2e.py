"""Reproducible, no-model smoke verification for the M4 release surface."""
from __future__ import annotations
import os, re, sys
from pathlib import Path
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def main() -> int:
    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ["SCENECHOICE_DEEPSEEK_API_KEY"] = ""
    os.environ["SCENECHOICE_DEEPSEEK_BASE_URL"] = "http://127.0.0.1:9"
    dist = ROOT / "frontend" / "dist"
    index = dist / "index.html"
    if not index.is_file():
        raise SystemExit("frontend/dist/index.html is missing. Run npm run build first.")
    html = index.read_text(encoding="utf-8")
    assets = re.findall(r'(?:src|href)="(/app/assets/[^"]+)"', html)
    if not assets or any(not (dist / asset.removeprefix("/app/")).is_file() for asset in assets):
        raise SystemExit("built index has missing /app/assets references")
    from app.main import create_app
    client = TestClient(create_app())
    assert client.get("/app").status_code == 200
    assert client.get("/app/").status_code == 200
    for asset in assets:
        assert client.get(asset).status_code == 200
    assert client.get("/app/assets/../main.py").status_code == 404
    assert client.get("/health").status_code == 200
    print(f"M4 E2E smoke PASS: /app, {len(assets)} assets, traversal 404, no model key")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
