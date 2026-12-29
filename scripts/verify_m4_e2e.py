"""Run the M4 release checks without ever calling a language model.

The script creates a disposable SQLite archive, mounts the supplied Vue build,
checks the legacy and new HTTP surfaces, and optionally drives the real page in
a 390x844 Playwright viewport. A missing Playwright installation is reported as
a skipped browser phase; the deterministic HTTP contract still runs.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Generator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "frontend" / "dist")
    parser.add_argument("--skip-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    return parser.parse_args()


def _secure_environment(database_url: str) -> None:
    """Make accidental paid calls impossible before importing app modules."""

    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ["SCENECHOICE_DEEPSEEK_API_KEY"] = ""
    os.environ["SCENECHOICE_DEEPSEEK_BASE_URL"] = "http://127.0.0.1:9"
    os.environ["SCENECHOICE_DATABASE_URL"] = database_url


def _blueprint_data(*, title: str) -> dict[str, Any]:
    episodes: list[dict[str, Any]] = []
    for number in range(1, 4):
        episodes.append(
            {
                "number": number,
                "objective": f"推进第 {number} 集",
                "conflict": "主播必须在真相与流量之间选择",
                "character_ids": ["anchor", "rival"],
                "required_events": ["出现新的直播证据"],
                "cliffhanger": "幕后账号突然上线" if number < 3 else None,
                "resolution": "证据公开，直播事故得到收束" if number == 3 else None,
                "choices": [
                    {
                        "id": f"e{number}_truth",
                        "text": "立即公开证据",
                        "intent": "选择真相",
                        "effects": [{"metric_id": "reputation", "delta": 12}],
                        "consequence_hint": "短期争议上升但获得信任",
                    },
                    {
                        "id": f"e{number}_traffic",
                        "text": "顺势制造悬念",
                        "intent": "选择流量",
                        "effects": [
                            {"metric_id": "reputation", "delta": -8},
                            {"metric_id": "mindset", "delta": -5},
                        ],
                        "consequence_hint": "热度上升但心态受损",
                    },
                ],
            }
        )
    return {
        "title": title,
        "logline": "一名小主播因误开全队麦卷入舆论风暴。",
        "genre": "直播职场",
        "theme": "真相与流量",
        "episode_count": 3,
        "characters": [
            {
                "id": "anchor",
                "name": "阿川",
                "role": "新人主播",
                "goal": "保住直播事业",
                "secret": "保存了完整录音",
                "personality": ["冲动", "讲义气"],
            },
            {
                "id": "rival",
                "name": "老K",
                "role": "竞争主播",
                "goal": "抢走流量",
                "secret": "参与了恶意剪辑",
                "personality": ["精明"],
            },
        ],
        "metrics": [
            {
                "id": "reputation",
                "name": "观众口碑",
                "description": "观众对主播的信任",
                "initial_value": 50,
                "low_label": "全网质疑",
                "high_label": "获得信任",
            },
            {
                "id": "mindset",
                "name": "主播心态",
                "description": "面对压力时的稳定程度",
                "initial_value": 50,
                "low_label": "濒临失控",
                "high_label": "冷静坚定",
            },
        ],
        "episodes": episodes,
        "endings": [
            {
                "id": "quit",
                "title": "黯然退网",
                "summary": "主播失去信任并选择离开。",
                "category": "low",
                "conditions": [{"metric_id": "reputation", "operator": "lt", "value": 30}],
                "priority": 1,
            },
            {
                "id": "comeback",
                "title": "逆风翻盘",
                "summary": "真相带来长期信任。",
                "category": "high",
                "conditions": [{"metric_id": "reputation", "operator": "gte", "value": 70}],
                "priority": 2,
            },
            {
                "id": "survive",
                "title": "带伤前行",
                "summary": "主播保住工作但付出代价。",
                "category": "mixed",
                "conditions": [
                    {"metric_id": "reputation", "operator": "gte", "value": 30},
                    {"metric_id": "reputation", "operator": "lt", "value": 70},
                ],
                "priority": 3,
            },
        ],
    }


def _seed_database(engine: Any) -> tuple[Any, str, str]:
    from sqlalchemy.orm import sessionmaker

    from app.models import (
        Base,
        EpisodeStatus,
        Narration,
        StateChangeEntityType,
        StateChangeEventType,
        StateChangeSource,
        StoryStateChange,
        StoryStatus,
    )
    from app.models.base import utcnow
    from app.schemas.story_blueprint import StoryBlueprint
    from app.services.story_store import save_blueprint

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        ready = save_blueprint(
            session,
            StoryBlueprint.model_validate(_blueprint_data(title="待开局示例")),
        )
        completed = save_blueprint(
            session,
            StoryBlueprint.model_validate(_blueprint_data(title="已完结示例")),
        )
        completed.status = StoryStatus.COMPLETED.value
        for episode in completed.episodes:
            episode.status = EpisodeStatus.COMPLETED.value
        ending = next(item for item in completed.endings if item.key == "survive")
        session.add(
            StoryStateChange(
                story=completed,
                sequence=2,
                entity_type=StateChangeEntityType.ENDING.value,
                entity_key=ending.key,
                event_type=StateChangeEventType.ENDING_REACHED.value,
                before_state=None,
                after_state={"title": ending.title, "category": ending.category},
                source=StateChangeSource.SYSTEM.value,
                occurred_at=utcnow(),
            )
        )
        session.add(
            Narration(
                story=completed,
                sequence=2,
                text="你把证据留在直播间，风暴终于在真相里慢慢停下。",
                model="fixture-model",
            )
        )
        session.commit()
        return factory, ready.public_id, completed.public_id


def _asset_paths(dist: Path) -> list[str]:
    index = dist / "index.html"
    if not index.is_file():
        raise RuntimeError(f"missing built frontend: {index}")
    html = index.read_text(encoding="utf-8")
    assets = re.findall(r'(?:src|href)="(/app/assets/[^"]+)"', html)
    if not assets:
        raise RuntimeError("frontend/dist/index.html has no /app/assets reference")
    for asset in assets:
        relative = Path(asset.removeprefix("/app/").replace("/", os.sep))
        if not (dist / relative).is_file():
            raise RuntimeError(f"missing referenced asset: {asset}")
    return assets


def _run_http_checks(application: Any, dist: Path, ready_id: str, completed_id: str) -> None:
    from fastapi.testclient import TestClient

    assets = _asset_paths(dist)
    with TestClient(application) as client:
        for path in ("/app", "/app/"):
            response = client.get(path)
            if response.status_code != 200 or "text/html" not in response.headers["content-type"]:
                raise RuntimeError(f"{path} did not serve HTML: {response.status_code}")
        for asset in assets:
            response = client.get(asset)
            if response.status_code != 200:
                raise RuntimeError(f"asset failed: {asset} -> {response.status_code}")
        if client.get("/app/assets/%2e%2e/index.html").status_code != 404:
            raise RuntimeError("encoded traversal was not rejected")
        if client.get("/app/assets/").status_code != 404:
            raise RuntimeError("empty asset path was not rejected")
        if client.get("/ui").status_code != 200:
            raise RuntimeError("legacy /ui route failed")
        root = client.get("/", follow_redirects=False)
        if root.status_code != 307 or root.headers.get("location") != "/ui":
            raise RuntimeError("root did not preserve the /ui redirect")
        if client.get("/health").status_code != 200:
            raise RuntimeError("health route failed")

        ready_state = client.get(f"/api/stories/{ready_id}/state")
        if ready_state.status_code != 200:
            raise RuntimeError("ready fixture state failed")
        episodes = ready_state.json()["data"]["episodes"]
        if episodes[0] != {"number": 1, "status": "planned"}:
            raise RuntimeError(f"ready fixture is not at episode 1: {episodes}")

        completed_state = client.get(f"/api/stories/{completed_id}/state")
        if completed_state.status_code != 200:
            raise RuntimeError("completed fixture state failed")
        data = completed_state.json()["data"]
        if data["reached_ending"]["ending_key"] != "survive":
            raise RuntimeError("completed fixture has no reached ending")
        if data["latest_narration"]["model"] != "fixture-model":
            raise RuntimeError("completed fixture has no cached narration")


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(port: int, process: subprocess.Popen[str]) -> None:
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"uvicorn exited early with code {process.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.15)
    raise RuntimeError("timed out waiting for the browser server")


def _run_browser_checks(dist: Path, port: int) -> str:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "browser phase skipped: Python Playwright is not installed"

    port = port or _free_port()
    child_code = (
        "from pathlib import Path; import sys, uvicorn; "
        "from app.main import create_app; "
        "uvicorn.run(create_app(frontend_dist_dir=Path(sys.argv[1])), "
        "host='127.0.0.1', port=int(sys.argv[2]), log_level='error')"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", child_code, str(dist), str(port)],
        cwd=str(ROOT),
        env=os.environ.copy(),
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_health(port, process)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 390, "height": 844})
                errors: list[str] = []
                page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
                page.on("pageerror", lambda error: errors.append(str(error)))
                requests: list[tuple[str, str]] = []
                page.on("request", lambda request: requests.append((request.method, request.url)))

                page.goto(f"http://127.0.0.1:{port}/app/", wait_until="networkidle")
                if errors:
                    raise RuntimeError(f"browser console errors: {errors}")
                if page.evaluate("document.documentElement.scrollWidth") > 390:
                    raise RuntimeError("390px viewport has horizontal overflow")

                page.get_by_role("button", name=re.compile("待开局示例")).click()
                page.get_by_text("第 1 集目标").wait_for()
                page.get_by_role("button", name=re.compile("立即公开证据")).click()
                page.get_by_text("第 2 集目标").wait_for(timeout=5000)

                page.get_by_role("button", name="← 列表").click()
                page.get_by_role("button", name=re.compile("已完结示例")).click()
                page.get_by_label("结局卡片").wait_for()
                if "你把证据留在直播间" not in page.locator("body").inner_text():
                    raise RuntimeError("cached narration was not rendered")
                before_reload = len(requests)
                page.reload(wait_until="networkidle")
                page.get_by_label("结局卡片").wait_for()
                if "你把证据留在直播间" not in page.locator("body").inner_text():
                    raise RuntimeError("cached narration was lost after reload")
                narration_posts = [
                    item for item in requests[before_reload:] if item[0] == "POST" and "/narrations/" in item[1]
                ]
                if narration_posts:
                    raise RuntimeError(f"reload triggered narration POST: {narration_posts}")
                browser.close()
        except PlaywrightError as exc:
            return f"browser phase skipped: Chromium is unavailable ({exc})"
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    return "browser phase PASS: 390x844 ready/play/ending/reload flow"


def main() -> int:
    args = _arguments()
    dist = args.dist_dir.expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix="scenechoice-m4-") as temporary:
        database_path = Path(temporary) / "fixture.sqlite3"
        _secure_environment(f"sqlite:///{database_path.as_posix()}")
        engine = None
        try:
            from app.config import get_settings

            get_settings.cache_clear()
            from app.db import engine as app_engine

            engine = app_engine
            factory, ready_id, completed_id = _seed_database(engine)
            from app.dependencies import get_db_session
            from app.main import create_app

            application = create_app(frontend_dist_dir=dist)

            def override_session() -> Generator[Any, None, None]:
                with factory() as session:
                    yield session

            application.dependency_overrides[get_db_session] = override_session
            _run_http_checks(application, dist, ready_id, completed_id)
            browser_message = (
                "browser phase skipped by flag"
                if args.skip_browser
                else _run_browser_checks(dist, args.port)
            )
            print(
                "M4 E2E smoke PASS: /app/assets, traversal 404, /ui + /health, "
                f"ready story {ready_id}, completed story {completed_id}; {browser_message}"
            )
            return 0
        except (AssertionError, OSError, RuntimeError, ValueError) as exc:
            raise SystemExit(f"M4 E2E smoke FAILED: {exc}") from exc
        finally:
            if engine is not None:
                engine.dispose()
            try:
                from app.config import get_settings

                get_settings.cache_clear()
            except ImportError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
