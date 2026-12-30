from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import stories
from app.main import create_app
from app.services.story_store import BlueprintVersionError
from app.schemas.story_blueprint import StoryBlueprint
from tests.blueprint_factory import valid_blueprint_data


def _blueprint() -> StoryBlueprint:
    return StoryBlueprint.model_validate(valid_blueprint_data())


def _loaded(status: str = "active") -> SimpleNamespace:
    return SimpleNamespace(
        story=SimpleNamespace(status=status),
        reached_ending=(SimpleNamespace(key="shared_truth", title="共同记忆", summary="继续前进", category="mixed") if status == "completed" else None),
        unlocked_characters=(
            [SimpleNamespace(key="anchor", name="主播", role="主角", goal="求真", secret="内部秘密")]
            if status == "completed" else None
        ),
    )


def test_export_uncompleted_archive_is_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stories, "load_blueprint", lambda *_: _blueprint())
    monkeypatch.setattr(stories, "load_story_state", lambda *_args, **_kwargs: _loaded())
    response = TestClient(create_app()).get("/api/stories/story-1/export")
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["ending"] is None and body["unlocked_character_cards"] is None
    assert all("secret" not in character for character in body["blueprint"]["characters"])
    assert "秘密" not in response.text


def test_export_completed_archive_includes_public_ending_and_cards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stories, "load_blueprint", lambda *_: _blueprint())
    monkeypatch.setattr(stories, "load_story_state", lambda *_args, **_kwargs: _loaded("completed"))
    body = TestClient(create_app()).get("/api/stories/story-1/export").json()["data"]
    assert body["ending"]["ending_key"] == "shared_truth"
    assert body["unlocked_character_cards"][0]["id"] == "anchor"
    assert all("secret" not in character for character in body["blueprint"]["characters"])


def test_export_not_found_and_unsupported_version(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(create_app())
    monkeypatch.setattr(stories, "load_blueprint", lambda *_: None)
    missing = client.get("/api/stories/missing/export")
    assert missing.status_code == 404 and missing.json()["code"] == 40401
    monkeypatch.setattr(stories, "load_blueprint", lambda *_: (_ for _ in ()).throw(BlueprintVersionError(99, 1)))
    unsupported = client.get("/api/stories/version/export")
    assert unsupported.status_code == 409 and unsupported.json()["code"] == 40902


def test_presets_include_mood_and_hex_accent_color() -> None:
    items = TestClient(create_app()).get("/api/stories/presets").json()["data"]["items"]
    assert len(items) == 3
    required = {"id", "title", "genre", "theme", "logline", "episode_count", "tagline", "mood", "accent_color"}
    for item in items:
        assert required <= item.keys()
        assert item["mood"]
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", item["accent_color"])
