"""HTTP and service contract for cached narration.

The engine tests pin the arithmetic; these pin the batch's core promise: one
player event is narrated once. A replay must answer from the stored row without
calling the provider, a failed validation must write nothing, and every failure
has a stable code.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import narrations as narrations_api
from app.blueprint_contract import BLUEPRINT_VERSION
from app.clients.deepseek import DeepSeekClientError, LlmReply
from app.dependencies import get_db_session
from app.main import create_app
from app.models import (
    Base,
    Narration,
    StateChangeEventType,
    Story,
    StoryStateChange,
)
from app.prompts.narration import build_messages
from app.schemas.story_blueprint import StoryBlueprint
from app.services import narrator
from app.services.narrator import load_context, validate_narration
from app.services.play_engine import advance_story
from app.services.story_store import BlueprintVersionError, save_blueprint
from app.api.narrations import get_narration_client
from tests.blueprint_factory import valid_blueprint_data


# 174 Hanzi, no Markdown, no JSON, no digits. Used as the "good" reply.
VALID_NARRATION = (
    "你把耳机往下一拉，把那段录音推到所有人面前。直播间里先是死一样的安静，"
    "紧接着弹幕像潮水一样涌上来。阿川愣在原地，手指悬在键盘上迟迟没有落下，"
    "屏幕的冷光把他的脸色照得发白。老K在连线那头冷笑了一声，却没有立刻接话。"
    "你听见自己的心跳压过了背景音乐，也听见有人在门外停下脚步。那一刻你明白，"
    "接下来每一句话都会被人反复放大，而你已经没有退路，只能把腰背挺直，"
    "迎着镜头把真相一个字一个字说完。"
)


class FakeNarrationClient:
    def __init__(self, outputs: list[str | Exception] | None = None) -> None:
        self.outputs = list(outputs) if outputs is not None else [VALID_NARRATION]
        self.calls: list[list[dict[str, str]]] = []
        self.json_modes: list[bool] = []

    async def complete(self, messages: list[dict[str, str]], *, json_mode: bool = True) -> LlmReply:
        self.calls.append(messages)
        self.json_modes.append(json_mode)
        if not self.outputs:
            raise AssertionError("fake narration client has no queued output")
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return LlmReply(output, "deepseek-chat", 11, 22)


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
def fake_client() -> FakeNarrationClient:
    return FakeNarrationClient()


@pytest.fixture
def api_client(
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_narration_client] = lambda: fake_client
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _create_story(
    factory: sessionmaker[Session], data: dict | None = None
) -> str:
    blueprint = StoryBlueprint.model_validate(data or valid_blueprint_data())
    with factory() as session:
        return save_blueprint(session, blueprint).public_id


def _advance(
    factory: sessionmaker[Session],
    public_id: str,
    choice: str = "e1_truth",
) -> int:
    with factory() as session:
        return advance_story(session, public_id, choice).sequence


def _choice_sequences(
    factory: sessionmaker[Session], public_id: str
) -> list[int]:
    """The narration anchor of every turn, in play order."""
    with factory() as session:
        return list(
            session.scalars(
                select(StoryStateChange.sequence)
                .join(Story, Story.id == StoryStateChange.story_id)
                .where(
                    Story.public_id == public_id,
                    StoryStateChange.event_type
                    == StateChangeEventType.CHOICE_SELECTED.value,
                )
                .order_by(StoryStateChange.sequence)
            )
        )


def _narration_count(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        return session.scalar(select(func.count()).select_from(Narration)) or 0


def _url(public_id: str, sequence: int) -> str:
    return f"/api/stories/{public_id}/narrations/{sequence}"


def test_first_read_generates_and_persists_one_narration(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    outcome_sequence = _advance(session_factory, public_id)
    turn_sequence = _choice_sequences(session_factory, public_id)[0]

    response = api_client.get(_url(public_id, outcome_sequence))

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["public_id"] == public_id
    # The turn's narration is addressed by its anchor, not by the row asked for.
    assert body["data"]["sequence"] == turn_sequence
    assert body["data"]["text"] == VALID_NARRATION
    assert body["data"]["model"] == "deepseek-chat"
    assert len(fake_client.calls) == 1
    assert _narration_count(session_factory) == 1


def test_replay_returns_the_same_text_without_calling_the_model_again(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    first = api_client.get(_url(public_id, sequence))
    second = api_client.get(_url(public_id, sequence))

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["data"]["text"] == second.json()["data"]["text"]
    assert len(fake_client.calls) == 1, "缓存命中不能再调用模型"
    assert _narration_count(session_factory) == 1


def test_one_turn_is_narrated_once_for_any_of_its_rows(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """P0 guard: one play action writes several player rows, one narration.

    Before the cache key became the turn anchor, each row generated its own
    text — five requests meant five rows and five model calls.
    """
    public_id = _create_story(session_factory)
    outcome_sequence = _advance(session_factory, public_id)
    turn_sequence = _choice_sequences(session_factory, public_id)[0]
    assert turn_sequence < outcome_sequence, "the turn must write several rows"
    # Extra outputs would only be consumed by the regression this test guards.
    fake_client.outputs = [VALID_NARRATION] * 6

    first = api_client.get(_url(public_id, turn_sequence))
    second = api_client.get(_url(public_id, outcome_sequence))

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["data"]["text"] == second.json()["data"]["text"]
    assert (
        first.json()["data"]["sequence"]
        == second.json()["data"]["sequence"]
        == turn_sequence
    )

    for sequence in range(2, outcome_sequence + 1):
        response = api_client.get(_url(public_id, sequence))
        assert response.status_code == 200, response.text
        assert response.json()["data"]["sequence"] == turn_sequence

    assert len(fake_client.calls) == 1, "一个回合只允许调用一次模型"
    assert _narration_count(session_factory) == 1


def test_second_turn_prompt_does_not_leak_the_first_turn(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    fake_client.outputs = [VALID_NARRATION, VALID_NARRATION]
    data = valid_blueprint_data()
    data["episodes"][0]["choices"][0]["text"] = "第一回合独有的选项文本"
    data["episodes"][1]["choices"][1]["text"] = "第二回合独有的选项文本"
    public_id = _create_story(session_factory, data)

    _advance(session_factory, public_id, "e1_truth")
    _advance(session_factory, public_id, "e2_traffic")
    first_turn, second_turn = _choice_sequences(session_factory, public_id)

    second = api_client.get(_url(public_id, second_turn))

    assert second.status_code == 200
    second_prompt = "\n".join(
        message["content"] for message in fake_client.calls[0]
    )
    assert "第二回合独有的选项文本" in second_prompt
    assert "第一回合独有的选项文本" not in second_prompt

    # Ask for the first turn only after turn two is archived: the next
    # choice's upper bound must keep turn two's metric changes out of it.
    first = api_client.get(_url(public_id, first_turn))

    assert first.status_code == 200
    first_prompt = "\n".join(
        message["content"] for message in fake_client.calls[1]
    )
    assert "第一回合独有的选项文本" in first_prompt
    assert "下降" not in first_prompt, "第一回合的旁白不能混入第二回合的变化"

    assert len(fake_client.calls) == 2
    assert _narration_count(session_factory) == 2


def test_fenced_reply_is_repaired_on_the_second_attempt(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    fake_client.outputs = [
        "```\n" + VALID_NARRATION + "\n```",
        VALID_NARRATION,
    ]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    assert response.status_code == 200
    assert response.json()["data"]["text"] == VALID_NARRATION
    assert len(fake_client.calls) == 2
    repair_message = fake_client.calls[1][-1]["content"]
    assert "没有通过校验" in repair_message
    assert "代码围栏" in repair_message
    assert _narration_count(session_factory) == 1


def test_three_rejected_replies_return_422_and_write_nothing(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    bad_reply = json.dumps({"narration": VALID_NARRATION}, ensure_ascii=False)
    fake_client.outputs = [bad_reply, bad_reply, bad_reply]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    body = response.json()
    assert response.status_code == 422
    assert body["code"] == 42202
    assert body["data"] is None
    assert len(fake_client.calls) == 3
    assert "JSON" in fake_client.calls[1][-1]["content"]
    assert _narration_count(session_factory) == 0, "三次被拒的生成不能落库"


def test_unknown_story_returns_404_with_40401(
    api_client: TestClient,
    fake_client: FakeNarrationClient,
) -> None:
    response = api_client.get(_url("does-not-exist", 1))

    body = response.json()
    assert response.status_code == 404
    assert body["code"] == 40401
    assert body["message"] == "story not found"
    assert fake_client.calls == []


@pytest.mark.parametrize("sequence", [1, 999])
def test_missing_or_generated_sequence_returns_404_with_40402(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    sequence: int,
) -> None:
    """1 is the generated ``story_created`` row; 999 is out of range."""
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    body = response.json()
    assert response.status_code == 404
    assert body["code"] == 40402
    assert body["data"] is None
    assert fake_client.calls == []


def test_player_event_before_the_choice_narrates_the_same_turn(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """Sequence 2 is the first turn's ``story_status_changed``.

    It is a player event written before ``choice_selected`` (sequence 3), so it
    must still resolve to the turn rather than answer 40402.
    """
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, 2))

    assert response.status_code == 200
    assert response.json()["data"]["text"] == VALID_NARRATION
    assert len(fake_client.calls) == 1


def test_unsupported_blueprint_version_returns_409_with_40902(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    with session_factory() as session:
        session.execute(
            text(
                "UPDATE stories SET blueprint_version = 0 "
                "WHERE public_id = :public_id"
            ),
            {"public_id": public_id},
        )
        session.commit()

    response = api_client.get(_url(public_id, sequence))

    body = response.json()
    assert response.status_code == 409
    assert body["code"] == 40902
    assert "blueprint version 0" in body["message"]
    assert "supports version 1" in body["message"]
    assert fake_client.calls == []
    assert _narration_count(session_factory) == 0


@pytest.mark.parametrize(
    ("text", "expected_issue"),
    [
        ("```\n" + VALID_NARRATION + "\n```", "代码围栏"),
        (json.dumps({"narration": VALID_NARRATION}, ensure_ascii=False), "JSON"),
        ("你" * 10, "过短"),
        ("你" * 401, "过长"),
        (VALID_NARRATION, None),
    ],
)
def test_validate_narration_rules(
    text: str, expected_issue: str | None
) -> None:
    issues = validate_narration(text)

    if expected_issue is None:
        assert issues == []
    else:
        assert any(expected_issue in issue for issue in issues)


def test_prompt_never_contains_character_secrets_or_metric_values(
    session_factory: sessionmaker[Session],
) -> None:
    data = valid_blueprint_data()
    public_id = _create_story(session_factory, data)
    sequence = _advance(session_factory, public_id)

    with session_factory() as session:
        context = load_context(session, public_id, sequence)
    assert context is not None
    rendered = "\n".join(message["content"] for message in build_messages(context))

    for character in data["characters"]:
        assert character["secret"] not in rendered, "secret 绝不能进入旁白 prompt"
    assert "阿川" in rendered
    assert "新人主播" in rendered
    # e1_truth leaves reputation=62 and mindset=50; neither may be read out.
    assert "62" not in rendered
    assert "50" not in rendered
    assert "reputation" not in rendered
    assert "明显上升" in rendered


def test_provider_failure_uses_the_existing_provider_error_mapping(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    fake_client.outputs = [
        DeepSeekClientError(
            "bad credentials", retryable=False, status_code=401
        )
    ]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    body = response.json()
    assert response.status_code == 503
    assert body["code"] == 50302
    assert _narration_count(session_factory) == 0


def test_insert_race_returns_the_winner_instead_of_a_500(
    monkeypatch: pytest.MonkeyPatch,
    session_factory: sessionmaker[Session],
) -> None:
    """Two first reads can both miss the cache; the loser must read back."""
    public_id = _create_story(session_factory)
    outcome_sequence = _advance(session_factory, public_id)
    turn_sequence = _choice_sequences(session_factory, public_id)[0]
    with session_factory() as session:
        story_id = session.scalar(
            select(Story.id).where(Story.public_id == public_id)
        )
        session.add(
            Narration(
                story_id=story_id,
                # The winner is stored under the turn anchor, which is why the
                # request for ``outcome_sequence`` must still find it.
                sequence=turn_sequence,
                text="winner text",
                model="other-model",
            )
        )
        session.commit()

    real_find = narrator._find_cached
    lookups = {"count": 0}

    def miss_once(session, story_id, requested_sequence):
        lookups["count"] += 1
        if lookups["count"] == 1:
            return None
        return real_find(session, story_id, requested_sequence)

    monkeypatch.setattr(narrator, "_find_cached", miss_once)
    client = FakeNarrationClient([VALID_NARRATION])

    with session_factory() as session:
        result = asyncio.run(
            narrator.generate(session, public_id, outcome_sequence, client=client)
        )

    assert result.text == "winner text"
    assert len(client.calls) == 1
    assert lookups["count"] == 2
    assert _narration_count(session_factory) == 1


def test_generation_asks_for_prose_not_json(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """旁白必须走「散文模式」，不能带 response_format=json_object。

    真机实测（2026-11-23）：带 json_object 时模型返回 176 个 token 的纯空格，
    校验判「0 个汉字」，重试三次后接口 422 —— 假 client 全绿也发现不了。
    这条断言让「请求参数」本身成为被测对象。
    """
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    assert api_client.get(_url(public_id, sequence)).status_code == 200
    assert fake_client.json_modes == [False]


def test_whitespace_only_reply_is_rejected_and_writes_nothing(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """模型吐纯空白就是退化输出，必须拒收且不落库。"""
    fake_client.outputs = [" " * 200, " " * 200, " " * 200]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    assert response.status_code == 422
    assert response.json()["code"] == 42202
    assert len(fake_client.calls) == 3
    assert _narration_count(session_factory) == 0


def _state(api_client: TestClient, public_id: str) -> dict:
    response = api_client.get(f"/api/stories/{public_id}/state")
    assert response.status_code == 200
    return response.json()["data"]


def test_state_reports_null_narration_before_any_narration(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """还没请求过旁白时必须是 null，而且 /state 不许偷偷生成。

    只读接口一旦顺手调模型，前端每刷新一次页面就花一次钱。
    """
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    data = _state(api_client, public_id)

    assert data["latest_narration"] is None
    assert fake_client.calls == [], "读取状态不许调用模型"


def test_state_returns_cached_narration_without_generating(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """生成过旁白之后，/state 直接带上那条，且模型调用次数不增加。"""
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    turn_sequence = _choice_sequences(session_factory, public_id)[0]
    assert api_client.get(_url(public_id, sequence)).status_code == 200
    calls_after_narration = len(fake_client.calls)

    data = _state(api_client, public_id)

    assert data["latest_narration"]["sequence"] == turn_sequence
    assert data["latest_narration"]["text"] == VALID_NARRATION
    assert len(fake_client.calls) == calls_after_narration, "读状态不许再生成一次"


def test_state_returns_the_newest_narration_of_two_turns(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """两个回合都有旁白时，取 sequence 大的那条（不能返回最旧的）。"""
    fake_client.outputs = [VALID_NARRATION, VALID_NARRATION]
    public_id = _create_story(session_factory)
    first_sequence = _advance(session_factory, public_id)
    assert api_client.get(_url(public_id, first_sequence)).status_code == 200
    second_sequence = _advance(session_factory, public_id, choice="e2_truth")
    assert api_client.get(_url(public_id, second_sequence)).status_code == 200
    anchors = _choice_sequences(session_factory, public_id)
    assert len(anchors) == 2

    data = _state(api_client, public_id)

    assert data["latest_narration"]["sequence"] == anchors[-1]
    assert data["latest_narration"]["sequence"] > anchors[0]


def test_generation_retries_transient_model_error(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """一次网络抖动不该变成用户可见的 503。

    故事规划那边早就会对可重试错误退避重试；旁白路径原本漏了这一步
    （AI 审查在 PR #14 上指出的阻塞项）。
    """
    fake_client.outputs = [
        DeepSeekClientError(
            "rate limited", retryable=True, status_code=429, retry_after_seconds=0
        ),
        VALID_NARRATION,
    ]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    assert response.status_code == 200
    assert len(fake_client.calls) == 2, "可重试错误之后必须再问一次"
    assert _narration_count(session_factory) == 1


def test_generation_does_not_retry_permanent_model_error(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    """凭证错这类不可重试错误不许重试，也不能落库。"""
    fake_client.outputs = [
        DeepSeekClientError("bad credentials", retryable=False, status_code=401)
    ]
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.get(_url(public_id, sequence))

    assert response.status_code == 503
    assert response.json()["code"] == 50302
    assert len(fake_client.calls) == 1, "不可重试错误只许问一次"
    assert _narration_count(session_factory) == 0


def test_post_persists_once_and_replays_across_turn_sequences(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    last = _advance(session_factory, public_id)
    anchor = _choice_sequences(session_factory, public_id)[0]
    assert anchor < last

    first = api_client.post(_url(public_id, last))
    assert first.status_code == 200
    assert first.headers["Cache-Control"] == "no-store"
    assert first.json()["data"]["sequence"] == anchor
    assert first.json()["data"]["text"] == VALID_NARRATION
    assert _narration_count(session_factory) == 1

    for method, sequence in [("POST", last), ("POST", anchor), ("GET", last)]:
        replay = api_client.request(method, _url(public_id, sequence))
        assert replay.status_code == 200
        assert replay.headers["Cache-Control"] == "no-store"
        assert replay.json() == first.json()
    assert len(fake_client.calls) == 1
    assert _narration_count(session_factory) == 1


def test_only_legacy_narration_get_is_deprecated(api_client: TestClient) -> None:
    paths = api_client.get("/openapi.json").json()["paths"]
    operations = paths["/api/stories/{public_id}/narrations/{sequence}"]
    assert operations["get"]["deprecated"] is True
    assert not operations["post"].get("deprecated", False)


def test_post_distinguishes_missing_story_and_event(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    for story, code in [("missing", 40401), (public_id, 40402)]:
        response = api_client.post(_url(story, 999))
        assert response.status_code == 404
        assert response.json()["code"] == code
    assert fake_client.calls == []


def test_post_rejects_unsupported_blueprint_version(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    with session_factory() as session:
        session.execute(
            text("UPDATE stories SET blueprint_version = 0 WHERE public_id = :id"),
            {"id": public_id},
        )
        session.commit()

    response = api_client.post(_url(public_id, sequence))
    assert response.status_code == 409
    assert response.json()["code"] == 40902
    assert fake_client.calls == []


@pytest.mark.parametrize(
    "outputs, status, code",
    [
        ([" "] * 3, 422, 42202),
        ([DeepSeekClientError("denied", retryable=False, status_code=401)], 503, 50302),
    ],
)
def test_post_model_failures_write_nothing(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    outputs: list[str | Exception],
    status: int,
    code: int,
) -> None:
    fake_client.outputs = outputs.copy()
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    response = api_client.post(_url(public_id, sequence))
    assert response.status_code == status
    assert response.json()["code"] == code
    assert len(fake_client.calls) == len(outputs)
    assert _narration_count(session_factory) == 0


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_narration_lookup_and_validation_errors_are_not_cached(
    api_client: TestClient, method: str
) -> None:
    for path, status in [
        (_url("missing", 1), 404),
        ("/api/stories/missing/narrations/invalid", 422),
    ]:
        response = api_client.request(method, path)
        assert response.status_code == status
        assert response.headers.get("Cache-Control") == "no-store"


@pytest.mark.parametrize("method", ["POST", "GET"])
@pytest.mark.parametrize(
    "outputs, status",
    [
        ([" "] * 3, 422),
        ([DeepSeekClientError("unavailable", retryable=False, status_code=502)], 502),
        ([DeepSeekClientError("denied", retryable=False, status_code=401)], 503),
    ],
)
def test_narration_generation_errors_are_not_cached(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    method: str,
    outputs: list[str | Exception],
    status: int,
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    fake_client.outputs = outputs.copy()

    response = api_client.request(method, _url(public_id, sequence))

    assert response.status_code == status
    assert response.headers.get("Cache-Control") == "no-store"


@pytest.mark.parametrize("method", ["POST", "GET"])
def test_narration_version_conflict_is_not_cached(
    api_client: TestClient, session_factory: sessionmaker[Session], method: str
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    with session_factory() as session:
        story = session.scalar(select(Story).where(Story.public_id == public_id))
        story.blueprint_version = 0
        session.commit()

    response = api_client.request(method, _url(public_id, sequence))

    assert response.status_code == 409
    assert response.headers.get("Cache-Control") == "no-store"


def test_unconfigured_narration_client_returns_uncached_50301() -> None:
    # conftest isolates the key and .env. Exercise the real client dependency.
    with TestClient(create_app()) as client:
        for method in ("POST", "GET"):
            response = client.request(method, _url("missing", 1))
            assert response.status_code == 503
            assert response.json()["code"] == 50301
            assert response.headers.get("Cache-Control") == "no-store"


def test_unconfigured_narration_client_saved_turn_is_uncached_and_writes_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """The real dependency failure must keep a saved, uncached turn write-free."""
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)
    app = create_app()

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        # Deliberately do not override get_narration_client: the missing-key
        # branch must come from the real dependency used by the route.
        with TestClient(app) as client:
            response = client.post(_url(public_id, sequence))
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["code"] == 50301
    assert response.headers.get("Cache-Control") == "no-store"
    assert _narration_count(session_factory) == 0


def test_first_narration_has_no_previous_recap_but_later_turns_retain_cached_context(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    first_text = VALID_NARRATION + "第一前情"
    second_text = VALID_NARRATION + "第二前情"
    third_text = VALID_NARRATION + "第三前情"
    fake_client.outputs = [first_text, second_text, third_text]
    public_id = _create_story(session_factory)

    first_sequence = _advance(session_factory, public_id, "e1_truth")
    second_sequence = _advance(session_factory, public_id, "e2_truth")
    third_sequence = _advance(session_factory, public_id, "e3_truth")
    for sequence in (first_sequence, second_sequence, third_sequence):
        response = api_client.post(_url(public_id, sequence))
        assert response.status_code == 200

    prompts = ["\n".join(message["content"] for message in call) for call in fake_client.calls]
    assert "前情回顾" not in prompts[0]
    assert "前情回顾" in prompts[1]
    assert first_text in prompts[1]
    assert second_text not in prompts[1]
    assert prompts[2].index(first_text) < prompts[2].index(second_text)
    assert third_text not in prompts[2]
    for prompt in prompts:
        assert "保存了完整录音" not in prompt
        assert "50" not in prompt


def test_previous_narration_context_is_trimmed_and_limited_to_recent_three(
    session_factory: sessionmaker[Session],
) -> None:
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id, "e1_truth")
    _advance(session_factory, public_id, "e2_truth")
    _advance(session_factory, public_id, "e3_truth")
    sequences = _choice_sequences(session_factory, public_id)
    long_text = "长" * 500
    with session_factory() as session:
        story_id = session.scalar(select(Story.id).where(Story.public_id == public_id))
        assert story_id is not None
        session.add_all(
            [
                Narration(story_id=story_id, sequence=sequence, text=text, model="test")
                for sequence, text in zip(
                    (1, 2, 3, 4, 5), ("一", "二", long_text, "四", "五"), strict=True
                )
            ]
        )
        session.commit()

    with session_factory() as session:
        context = load_context(session, public_id, sequences[2])

    assert context is not None
    assert [item.sequence for item in context.previous_narrations] == [3, 4, 5]
    assert context.previous_narrations[0].text == "长" * 449 + "…"


def test_previous_narrations_never_cross_story_boundaries(
    session_factory: sessionmaker[Session],
) -> None:
    first_id = _create_story(session_factory)
    second_id = _create_story(session_factory)
    _advance(session_factory, first_id, "e1_truth")
    _advance(session_factory, second_id, "e1_truth")
    first_anchor = _choice_sequences(session_factory, first_id)[0]
    second_anchor = _choice_sequences(session_factory, second_id)[0]
    with session_factory() as session:
        first_story_id = session.scalar(select(Story.id).where(Story.public_id == first_id))
        second_story_id = session.scalar(select(Story.id).where(Story.public_id == second_id))
        assert first_story_id is not None and second_story_id is not None
        session.add_all(
            [
                Narration(story_id=first_story_id, sequence=first_anchor, text="甲存档旁白", model="test"),
                Narration(story_id=second_story_id, sequence=second_anchor, text="乙存档旁白", model="test"),
            ]
        )
        session.commit()
    _advance(session_factory, first_id, "e2_truth")
    second_anchor_round_two = _choice_sequences(session_factory, first_id)[1]

    with session_factory() as session:
        context = load_context(session, first_id, second_anchor_round_two)

    assert context is not None
    assert [item.text for item in context.previous_narrations] == ["甲存档旁白"]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_narration_method_not_allowed_is_not_cached(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    method: str,
) -> None:
    public_id = _create_story(session_factory)
    sequence = _advance(session_factory, public_id)

    for path in (_url("missing", 1), _url(public_id, sequence)):
        response = api_client.request(method, path)
        assert response.status_code == 405
        assert response.headers.get("Cache-Control") == "no-store"

    # Unrelated routes must not inherit NoStoreRoute's Cache-Control header on 405.
    unrelated = api_client.request(method, "/health")
    assert unrelated.status_code == 405
    assert unrelated.headers.get("Cache-Control") != "no-store"


def test_middleware_applies_route_headers_when_partial_match_omits_scope_route() -> None:
    from fastapi import Request, Response
    from app.api.narrations import NoStoreRoute
    from app.middleware import add_request_context

    app = create_app()
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "PUT",
        "path": "/api/stories/missing/narrations/1",
        "raw_path": b"/api/stories/missing/narrations/1",
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": [],
        "app": app,
    }

    async def partial_405(_request: Request) -> Response:
        return Response(
            status_code=405,
            headers={"Cache-Control": "public, max-age=60"},
        )

    included_resp = asyncio.run(add_request_context(Request(scope), partial_405))
    assert included_resp.status_code == 405
    assert included_resp.headers.get("Cache-Control") == "no-store"

    # Also cover flat route lists (e.g. Starlette Router / older FastAPI) where
    # app.routes holds APIRoute subclasses directly and scope["route"] is unset.
    flat_route = NoStoreRoute(
        "/api/stories/{public_id}/narrations/{sequence}",
        endpoint=partial_405,
        methods=["POST"],
    )
    flat_app = type("FlatRouterStub", (), {"routes": [flat_route]})()
    flat_scope = {**scope, "app": flat_app}
    flat_resp = asyncio.run(add_request_context(Request(flat_scope), partial_405))
    assert flat_resp.status_code == 405
    assert flat_resp.headers.get("Cache-Control") == "no-store"


def test_same_prefix_story_routes_do_not_get_no_store_on_405(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    public_id = _create_story(session_factory)

    for path in (f"/api/stories/{public_id}", f"/api/stories/{public_id}/state"):
        response = api_client.put(path)
        assert response.status_code == 405
        assert "no-store" not in response.headers.get("Cache-Control", "")


def test_openapi_operation_ids_are_unique_across_all_endpoints(
    api_client: TestClient,
) -> None:
    schema = api_client.get("/openapi.json").json()
    http_methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    seen: dict[str, str] = {}

    for path, path_item in schema["paths"].items():
        for method, operation in path_item.items():
            if method.lower() not in http_methods or not isinstance(operation, dict):
                continue
            operation_id = operation.get("operationId")
            assert isinstance(operation_id, str) and operation_id, (
                f"missing operationId for {method.upper()} {path}"
            )
            location = f"{method.upper()} {path}"
            assert operation_id not in seen, (
                f"duplicate operationId {operation_id!r} on {location} and {seen[operation_id]}"
            )
            seen[operation_id] = location

    narration_ops = schema["paths"]["/api/stories/{public_id}/narrations/{sequence}"]
    assert narration_ops["post"]["operationId"] != narration_ops["get"]["operationId"]


def test_middleware_partial_match_ignores_coarse_mounts_and_inconsistent_leaves() -> None:
    from fastapi import Request, Response
    from fastapi.routing import APIRoute
    from starlette.routing import Mount, Route
    from app.api.narrations import NoStoreRoute
    from app.middleware import add_request_context

    async def dummy(_request: Request) -> Response:
        return Response(status_code=405)

    class CustomMount(Mount):
        response_headers = {"Cache-Control": "no-store"}

    mounted_app = type(
        "MountedStub",
        (),
        {
            "routes": [
                CustomMount(
                    "/api",
                    routes=[
                        NoStoreRoute("/secret", endpoint=dummy, methods=["POST"]),
                        Route("/public", endpoint=dummy, methods=["GET"]),
                    ],
                ),
                NoStoreRoute("/mixed", endpoint=dummy, methods=["POST"]),
                APIRoute("/mixed", endpoint=dummy, methods=["GET"]),
            ]
        },
    )()

    def _make_scope(path: str) -> dict:
        return {
            "type": "http",
            "http_version": "1.1",
            "method": "PUT",
            "path": path,
            "raw_path": path.encode("ascii"),
            "root_path": "",
            "scheme": "http",
            "query_string": b"",
            "headers": [],
            "app": mounted_app,
        }

    # Exact leaf under Mount gets NoStoreRoute's header on 405.
    secret_resp = asyncio.run(add_request_context(Request(_make_scope("/api/secret")), dummy))
    assert secret_resp.headers.get("Cache-Control") == "no-store"

    # Sibling route and unmatched subpath under coarse Mount must NOT inherit no-store.
    for non_secret_path in ("/api/public", "/api/unmatched"):
        resp = asyncio.run(
            add_request_context(Request(_make_scope(non_secret_path)), dummy)
        )
        assert "no-store" not in resp.headers.get("Cache-Control", "")

    # Mixed path where leaf operations do not agree on response_headers must not apply no-store on 405.
    mixed_resp = asyncio.run(add_request_context(Request(_make_scope("/mixed")), dummy))
    assert "no-store" not in mixed_resp.headers.get("Cache-Control", "")


@pytest.mark.parametrize("nostore_first", [True, False])
def test_real_fastapi_mixed_route_405_is_order_independent(
    nostore_first: bool,
) -> None:
    from fastapi import APIRouter, FastAPI
    from app.api.narrations import NoStoreRoute
    from app.middleware import add_request_context

    nostore_router = APIRouter(route_class=NoStoreRoute)

    @nostore_router.post("/mixed")
    async def post_mixed() -> dict[str, str]:
        return {"method": "POST"}

    normal_router = APIRouter()

    @normal_router.get("/mixed")
    async def get_mixed() -> dict[str, str]:
        return {"method": "GET"}

    app = FastAPI()
    app.middleware("http")(add_request_context)
    routers = (
        (nostore_router, normal_router)
        if nostore_first
        else (normal_router, nostore_router)
    )
    for router in routers:
        app.include_router(router)

    with TestClient(app) as client:
        post_resp = client.post("/mixed")
        assert post_resp.status_code == 200
        assert post_resp.headers.get("Cache-Control") == "no-store"

        get_resp = client.get("/mixed")
        assert get_resp.status_code == 200
        assert "no-store" not in get_resp.headers.get("Cache-Control", "")

        put_resp = client.put("/mixed")
        assert put_resp.status_code == 405
        assert "no-store" not in put_resp.headers.get("Cache-Control", "")


def test_real_fastapi_mount_preserves_subapp_405_headers_without_404_bleed() -> None:
    from fastapi import APIRouter, FastAPI
    from app.api.narrations import NoStoreRoute
    from app.middleware import add_request_context

    sub_app = FastAPI()
    sub_nostore = APIRouter(route_class=NoStoreRoute)

    @sub_nostore.post("/items/{item_id}")
    async def create_sub_item(item_id: str) -> dict[str, str]:
        return {"item_id": item_id}

    sub_public = APIRouter()

    @sub_public.get("/public")
    async def read_sub_public() -> dict[str, str]:
        return {"ok": "true"}

    sub_app.include_router(sub_nostore)
    sub_app.include_router(sub_public)

    top_nostore = APIRouter(route_class=NoStoreRoute)

    @top_nostore.post("/{slug}")
    async def create_top_slug(slug: str) -> dict[str, str]:
        return {"slug": slug}

    app = FastAPI()
    app.middleware("http")(add_request_context)
    app.mount("/sub", sub_app)
    app.include_router(top_nostore)

    with TestClient(app) as client:
        sub_405 = client.put("/sub/items/42")
        assert sub_405.status_code == 405
        assert sub_405.headers.get("Cache-Control") == "no-store"

        sub_public_405 = client.put("/sub/public")
        assert sub_public_405.status_code == 405
        assert "no-store" not in sub_public_405.headers.get("Cache-Control", "")

        # Must NOT match top-level POST /{slug} via post-Mount mutated root_path.
        sub_404 = client.get("/sub/unmatched")
        assert sub_404.status_code == 404
        assert "no-store" not in sub_404.headers.get("Cache-Control", "")

        top_post = client.post("/hello")
        assert top_post.status_code == 200
        assert top_post.headers.get("Cache-Control") == "no-store"

        top_405 = client.put("/hello")
        assert top_405.status_code == 405
        assert top_405.headers.get("Cache-Control") == "no-store"


@pytest.mark.parametrize(
    ("mode", "mode_label"),
    [("do", "行动"), ("say", "对话"), ("story", "叙事推动"), ("see", "观察")],
)
def test_free_action_persists_mode_and_injects_it_into_narration_prompt(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    mode: str,
    mode_label: str,
) -> None:
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    response = api_client.post(
        f"/api/stories/{public_id}/actions",
        json={"mode": mode, "text": "观察门缝后再决定下一步"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()["data"]
    assert payload["public_id"] == public_id
    assert payload["sequence"] > 0
    assert len(fake_client.calls) == 1
    prompt = "\n".join(item["content"] for item in fake_client.calls[0])
    assert f"玩家自由行动类型：{mode_label}" in prompt
    assert "玩家自由行动原文：观察门缝后再决定下一步" in prompt
    if mode == "see":
        assert "不要替玩家做决定" in prompt

    with session_factory() as session:
        action = session.scalar(
            select(StoryStateChange).where(
                StoryStateChange.story_id == session.scalar(
                    select(Story.id).where(Story.public_id == public_id)
                ),
                StoryStateChange.event_type == "player_action",
            )
        )
    assert action is not None
    assert action.after_state == {"mode": mode, "text": "观察门缝后再决定下一步"}


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "do", "text": ""},
        {"mode": "do", "text": "   \n\t"},
        {"mode": "do", "text": "x" * 501},
        {"mode": "invalid", "text": "有效内容"},
    ],
)
def test_free_action_rejects_invalid_payload_without_writing_or_calling_model(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    payload: dict[str, str],
) -> None:
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    response = api_client.post(f"/api/stories/{public_id}/actions", json=payload)

    assert response.status_code == 422
    assert response.json()["code"] == 422
    assert fake_client.calls == []
    with session_factory() as session:
        story_id = session.scalar(select(Story.id).where(Story.public_id == public_id))
        count = session.scalar(
            select(func.count()).select_from(StoryStateChange).where(
                StoryStateChange.story_id == story_id,
                StoryStateChange.event_type == "player_action",
            )
        )
    assert count == 0


def test_free_action_requires_a_started_player_turn(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)

    response = api_client.post(
        f"/api/stories/{public_id}/actions",
        json={"mode": "do", "text": "先观察房间"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == 40402
    assert fake_client.calls == []
    with session_factory() as session:
        story_id = session.scalar(select(Story.id).where(Story.public_id == public_id))
        count = session.scalar(
            select(func.count()).select_from(StoryStateChange).where(
                StoryStateChange.story_id == story_id,
                StoryStateChange.event_type == "player_action",
            )
        )
    assert count == 0


def test_free_action_maps_unsupported_blueprint_before_writing(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
) -> None:
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)
    with session_factory() as session:
        story = session.scalar(select(Story).where(Story.public_id == public_id))
        assert story is not None
        story.blueprint_version = BLUEPRINT_VERSION + 1
        session.commit()

    response = api_client.post(
        f"/api/stories/{public_id}/actions",
        json={"mode": "do", "text": "检查门锁"},
    )

    assert response.status_code == 409
    assert response.json()["code"] == 40902
    assert fake_client.calls == []
    with session_factory() as session:
        story_id = session.scalar(select(Story.id).where(Story.public_id == public_id))
        count = session.scalar(
            select(func.count()).select_from(StoryStateChange).where(
                StoryStateChange.story_id == story_id,
                StoryStateChange.event_type == "player_action",
            )
        )
    assert count == 0


def test_free_action_rolls_back_player_event_when_narrator_rejects_version(
    api_client: TestClient,
    session_factory: sessionmaker[Session],
    fake_client: FakeNarrationClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public_id = _create_story(session_factory)
    _advance(session_factory, public_id)

    async def reject_version(*args: object, **kwargs: object) -> object:
        raise BlueprintVersionError(stored=BLUEPRINT_VERSION + 1, supported=BLUEPRINT_VERSION)

    monkeypatch.setattr(narrations_api, "generate", reject_version)
    response = api_client.post(
        f"/api/stories/{public_id}/actions",
        json={"mode": "see", "text": "观察墙上的裂痕"},
    )

    assert response.status_code == 409
    assert response.json()["code"] == 40902
    assert fake_client.calls == []
    with session_factory() as session:
        story_id = session.scalar(select(Story.id).where(Story.public_id == public_id))
        count = session.scalar(
            select(func.count()).select_from(StoryStateChange).where(
                StoryStateChange.story_id == story_id,
                StoryStateChange.event_type == "player_action",
            )
        )
    assert count == 0
