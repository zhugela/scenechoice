"""Contract tests for deterministic parallel story forks."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.narrations import get_narration_client
from app.clients.deepseek import LlmReply
from app.dependencies import get_db_session
from app.main import create_app
from app.models import Base, Narration, Story, StoryStateChange
from app.schemas.story_blueprint import StoryBlueprint
from app.services.story_fork import StoryForkPointError
from app.services.story_store import save_blueprint
from app.services.story_store import load_blueprint
from tests.test_narrations import VALID_NARRATION
from tests.blueprint_factory import valid_blueprint_data


class FakeNarrationClient:
    def __init__(self) -> None:
        self.calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, json_mode: bool = True
    ) -> LlmReply:
        self.calls += 1
        return LlmReply(VALID_NARRATION, "fake-narrator", 7, 11)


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
def fork_client(
    session_factory: sessionmaker[Session],
) -> Generator[tuple[TestClient, FakeNarrationClient], None, None]:
    app = create_app()
    fake = FakeNarrationClient()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_narration_client] = lambda: fake
    try:
        with TestClient(app) as client:
            yield client, fake
    finally:
        app.dependency_overrides.clear()


def _create_story(factory: sessionmaker[Session], data: dict | None = None) -> str:
    blueprint = StoryBlueprint.model_validate(data or valid_blueprint_data())
    with factory() as session:
        return save_blueprint(session, blueprint).public_id


def _play(client: TestClient, public_id: str, *choices: str) -> None:
    for choice in choices:
        response = client.post(
            f"/api/stories/{public_id}/play", json={"choice_key": choice}
        )
        assert response.status_code == 200


def _state(client: TestClient, public_id: str) -> dict:
    response = client.get(f"/api/stories/{public_id}/state")
    assert response.status_code == 200
    return response.json()["data"]


def _choice_sequences(factory: sessionmaker[Session], public_id: str) -> list[int]:
    with factory() as session:
        story_id = session.scalar(
            select(Story.id).where(Story.public_id == public_id)
        )
        return list(
            session.scalars(
                select(StoryStateChange.sequence)
                .where(
                    StoryStateChange.story_id == story_id,
                    StoryStateChange.event_type == "choice_selected",
                )
                .order_by(StoryStateChange.sequence.asc())
            )
        )


def _counts(factory: sessionmaker[Session]) -> tuple[int, int, int]:
    with factory() as session:
        return (
            session.scalar(select(func.count()).select_from(Story)) or 0,
            session.scalar(select(func.count()).select_from(StoryStateChange)) or 0,
            session.scalar(select(func.count()).select_from(Narration)) or 0,
        )


def test_from_episode_one_creates_clean_ready_fork_without_touching_source(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    before = _counts(session_factory)

    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 1})

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["source_public_id"] == source_id
    assert data["public_id"] != source_id
    assert data["from_episode"] == 1
    assert data["replayed_choices"] == 0
    assert data["copied_narrations"] == 0
    assert data["status"] == "ready"
    assert data["last_sequence"] == 1
    assert _counts(session_factory) == (before[0] + 1, before[1] + 1, before[2])


@pytest.mark.parametrize(
    ("from_episode", "expected_reputation"), [(2, 62), (3, 74)]
)
def test_completed_story_fork_replays_prefix_and_can_reach_a_new_ending(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
    from_episode: int,
    expected_reputation: int,
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    _play(client, source_id, "e1_truth", "e2_truth", "e3_truth")
    source_before = _state(client, source_id)

    response = client.post(
        f"/api/stories/{source_id}/fork", json={"from_episode": from_episode}
    )

    assert response.status_code == 201
    fork_data = response.json()["data"]
    assert fork_data["replayed_choices"] == from_episode - 1
    assert fork_data["status"] == "in_progress"
    assert dict((item["metric_id"], item["current_value"]) for item in fork_data["metrics"])[
        "reputation"
    ] == expected_reputation
    assert fork_data["episodes"][from_episode - 1]["status"] == "in_progress"

    fork_id = fork_data["public_id"]
    remaining = [f"e{episode}_traffic" for episode in range(from_episode, 4)]
    _play(client, fork_id, *remaining)
    fork_state = _state(client, fork_id)

    assert fork_state["status"] == "completed"
    assert fork_state["reached_ending"]["ending_key"] == "survive"
    assert _state(client, source_id) == source_before


def test_fork_copies_only_cached_prefix_narrations_and_keeps_archives_isolated(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
) -> None:
    client, fake = fork_client
    source_id = _create_story(session_factory)
    for choice in ("e1_truth", "e2_truth", "e3_truth"):
        outcome = client.post(
            f"/api/stories/{source_id}/play", json={"choice_key": choice}
        ).json()["data"]
        assert client.post(
            f"/api/stories/{source_id}/narrations/{outcome['sequence']}"
        ).status_code == 200
    assert fake.calls == 3
    source_anchors = _choice_sequences(session_factory, source_id)

    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 3})
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["copied_narrations"] == 2
    fork_id = data["public_id"]
    fork_anchors = _choice_sequences(session_factory, fork_id)

    with session_factory() as session:
        fork_narrations = list(
            session.scalars(
                select(Narration)
                .join(Story, Story.id == Narration.story_id)
                .where(Story.public_id == fork_id)
                .order_by(Narration.sequence.asc())
            )
        )
    assert [row.sequence for row in fork_narrations] == fork_anchors[:2]
    assert len(fork_narrations) == 2
    assert source_anchors[2] not in [row.sequence for row in fork_narrations]

    before_calls = fake.calls
    for anchor in fork_anchors[:2]:
        replay = client.post(f"/api/stories/{fork_id}/narrations/{anchor}")
        assert replay.status_code == 200
    assert fake.calls == before_calls


def test_fork_rejects_invalid_points_and_preserves_database(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    before = _counts(session_factory)

    for payload, code in [
        ({"from_episode": 4}, 40905),
        ({"from_episode": 3}, 40905),
    ]:
        response = client.post(f"/api/stories/{source_id}/fork", json=payload)
        assert response.status_code == 409
        assert response.json()["code"] == code
        assert _counts(session_factory) == before

    missing = client.post("/api/stories/missing/fork", json={"from_episode": 1})
    assert missing.status_code == 404
    assert missing.json()["code"] == 40401
    assert _counts(session_factory) == before

    for payload in ({"from_episode": 0}, {"from_episode": 6}, {"from_episode": 1, "extra": True}):
        response = client.post(f"/api/stories/{source_id}/fork", json=payload)
        assert response.status_code == 422
    assert _counts(session_factory) == before


def test_fork_rejects_unsupported_source_version_without_writing(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    with session_factory() as session:
        session.execute(
            text("UPDATE stories SET blueprint_version = 0 WHERE public_id = :id"),
            {"id": source_id},
        )
        session.commit()
    before = _counts(session_factory)

    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 1})

    assert response.status_code == 409
    assert response.json()["code"] == 40902
    assert _counts(session_factory) == before


def test_fork_rolls_back_new_archive_when_replay_fails(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    _play(client, source_id, "e1_truth", "e2_truth")
    before = _counts(session_factory)

    import app.services.story_fork as story_fork

    original = story_fork.advance_story
    calls = 0

    def fail_on_second(session: Session, public_id: str, choice_key: str):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise StoryForkPointError("simulated replay failure")
        return original(session, public_id, choice_key)

    monkeypatch.setattr(story_fork, "advance_story", fail_on_second)
    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 3})

    assert response.status_code == 409
    assert response.json()["code"] == 40905
    assert _counts(session_factory) == before


def test_fork_works_with_file_sqlite_and_fresh_sessions(tmp_path) -> None:
    """The savepoint boundary must also hold with SQLite's normal QueuePool."""
    database_url = f"sqlite:///{tmp_path / 'fork.db'}"
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def configure_file_sqlite(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000

        with TestClient(app) as client:
            source_id = _create_story(factory)
            _play(client, source_id, "e1_truth")
            with factory() as session:
                source = session.scalar(
                    select(Story).where(Story.public_id == source_id)
                )
                assert source is not None
                source_snapshot = (
                    source.status,
                    {metric.key: metric.current_value for metric in source.metrics},
                    [
                        (change.sequence, change.event_type, change.entity_key)
                        for change in source.state_changes
                    ],
                )

            response = client.post(
                f"/api/stories/{source_id}/fork", json={"from_episode": 2}
            )
            assert response.status_code == 201
            fork_id = response.json()["data"]["public_id"]

        with factory() as session:
            source = session.scalar(select(Story).where(Story.public_id == source_id))
            fork = session.scalar(select(Story).where(Story.public_id == fork_id))
            assert source is not None and fork is not None
            assert load_blueprint(session, source_id) is not None
            assert load_blueprint(session, fork_id) is not None
            assert (
                source.status,
                {metric.key: metric.current_value for metric in source.metrics},
                [
                    (change.sequence, change.event_type, change.entity_key)
                    for change in source.state_changes
                ],
            ) == source_snapshot
            assert fork.status == "in_progress"
            assert len(fork.state_changes) > 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_fork_rejects_corrupted_blueprint_without_writing(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    with session_factory() as session:
        session.execute(
            text(
                "UPDATE characters SET personality = :personality "
                "WHERE story_id = (SELECT id FROM stories WHERE public_id = :public_id) "
                "AND key = 'anchor'"
            ),
            {"personality": "abc", "public_id": source_id},
        )
        session.commit()
    before = _counts(session_factory)

    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 1})

    assert response.status_code == 500
    assert response.json()["code"] == 50003
    assert _counts(session_factory) == before


@pytest.mark.parametrize(
    ("entity_key", "after_state"),
    [("e2_truth", {"episode": 2}), ("not_a_choice", {"episode": 1})],
    ids=["non_contiguous_episode", "invalid_choice_key"],
)
def test_fork_rejects_dirty_choice_prefix_without_writing(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
    entity_key: str,
    after_state: dict[str, int],
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    with session_factory() as session:
        story = session.scalar(select(Story).where(Story.public_id == source_id))
        assert story is not None
        session.add(
            StoryStateChange(
                story_id=story.id,
                sequence=2,
                entity_type="choice",
                entity_key=entity_key,
                event_type="choice_selected",
                before_state=None,
                after_state=after_state,
                source="player",
            )
        )
        session.commit()
    before = _counts(session_factory)

    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 2})

    assert response.status_code == 409
    assert response.json()["code"] == 40905
    assert _counts(session_factory) == before


def test_fork_rolls_back_when_result_loading_fails(
    fork_client: tuple[TestClient, FakeNarrationClient],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = fork_client
    source_id = _create_story(session_factory)
    before = _counts(session_factory)

    import app.services.story_fork as story_fork

    def fail_loading(session: Session, public_id: str) -> Story:
        raise RuntimeError("simulated result loading failure")

    monkeypatch.setattr(story_fork, "_load_result_story", fail_loading)
    response = client.post(f"/api/stories/{source_id}/fork", json={"from_episode": 1})

    assert response.status_code == 500
    assert _counts(session_factory) == before


