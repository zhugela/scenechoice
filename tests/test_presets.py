"""Contracts for the official no-model story preset catalog."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.dependencies import get_db_session
from app.main import create_app
from app.models import Base, Story
from app.services.blueprint_validator import BlueprintValidator
from app.services.path_simulator import check_story_blueprint, simulate_blueprint_paths
from app.services.presets import get_story_preset, list_story_presets


@pytest.fixture
def session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def preset_client(session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("preset_id", ["midnight_echo", "promotion_eve", "last_subway"])
def test_every_official_preset_passes_static_and_playable_path_gates(preset_id: str) -> None:
    preset = get_story_preset(preset_id)

    assert BlueprintValidator().validate(preset.blueprint) == []
    checked = check_story_blueprint(preset.blueprint)
    simulated = simulate_blueprint_paths(preset.blueprint)
    assert checked.is_structurally_valid is True
    assert checked.is_playable_complete is True
    assert simulated.dead_end_count == 0
    assert simulated.unreachable_ending_ids == []


def test_preset_catalog_returns_isolated_blueprint_copies() -> None:
    first = list_story_presets()[0]
    first.blueprint.title = "被测试修改"

    assert get_story_preset(first.id).blueprint.title != "被测试修改"


def test_list_endpoint_returns_three_presets_without_path_parameter_hijack(
    preset_client: TestClient,
) -> None:
    response = preset_client.get("/api/stories/presets")

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["data"]["items"]] == [
        "midnight_echo",
        "promotion_eve",
        "last_subway",
    ]
    assert all(
        set(item) == {"id", "title", "genre", "theme", "logline", "episode_count", "tagline", "mood", "accent_color"}
        for item in body["data"]["items"]
    )


@pytest.mark.parametrize(
    ("preset_id", "choice_prefix"),
    [("midnight_echo", "m"), ("promotion_eve", "p"), ("last_subway", "s")],
)
def test_starting_a_preset_creates_independent_archives_that_play_to_ending(
    preset_client: TestClient,
    session_factory: sessionmaker[Session],
    preset_id: str,
    choice_prefix: str,
) -> None:
    first = preset_client.post(f"/api/stories/presets/{preset_id}/start")
    second = preset_client.post(f"/api/stories/presets/{preset_id}/start")
    assert first.status_code == second.status_code == 201
    first_id = first.json()["data"]["public_id"]
    second_id = second.json()["data"]["public_id"]
    assert first_id != second_id

    for public_id in (first_id, second_id):
        for episode in range(1, 4):
            played = preset_client.post(
                f"/api/stories/{public_id}/play",
                json={"choice_key": f"{choice_prefix}{episode}_expose"},
            )
            assert played.status_code == 200, played.text
        state = preset_client.get(f"/api/stories/{public_id}/state")
        assert state.status_code == 200
        data = state.json()["data"]
        assert data["status"] == "completed"
        assert data["reached_ending"] is not None
        assert len(data["unlocked_character_cards"]) == 2

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Story)) == 2


def test_unknown_preset_returns_40403_without_writing(
    preset_client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        before = session.scalar(select(func.count()).select_from(Story)) or 0

    response = preset_client.post("/api/stories/presets/unknown_preset/start")

    assert response.status_code == 404
    assert response.json()["code"] == 40403
    with session_factory() as session:
        assert (session.scalar(select(func.count()).select_from(Story)) or 0) == before
