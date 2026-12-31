"""HTTP contracts for persisted story archives."""

from datetime import datetime
from typing import Any, Literal

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.story_blueprint import StoryBlueprint


class CreateStoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inspiration: str = Field(min_length=5, max_length=500)
    episode_count: Literal[3, 5] = 3


class StorySummary(BaseModel):
    public_id: str
    title: str
    logline: str
    genre: str
    theme: str
    episode_count: int
    status: str
    created_at: datetime
    updated_at: datetime


class StoryCreatedData(StorySummary):
    pass


class StoryDetailData(BaseModel):
    public_id: str
    blueprint: StoryBlueprint


class StoryPresetSummary(BaseModel):
    id: str
    title: str
    genre: str
    theme: str
    logline: str
    episode_count: int
    tagline: str
    mood: str | None = None
    accent_color: str | None = None


class StoryPresetListData(BaseModel):
    items: list[StoryPresetSummary]


class StoryPresetListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryPresetListData


class MetricState(BaseModel):
    metric_id: str
    current_value: int = Field(ge=0, le=100)


class EpisodeState(BaseModel):
    number: int = Field(ge=1, le=5)
    status: str


class StoryStateChangeData(BaseModel):
    sequence: int = Field(ge=1)
    entity_type: str
    entity_key: str
    event_type: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    source: str
    occurred_at: datetime


class LatestNarration(BaseModel):
    """The newest narration already stored for this story, read-only.

    ``/state`` must never generate prose: it is a read endpoint, and a GET that
    spends money on a model call is a bug. When nothing has been narrated yet
    the whole field is ``null`` so the client can tell "no narration" from
    "empty narration".
    """

    sequence: int = Field(ge=1)
    text: str
    model: str


class ReachedEnding(BaseModel):
    ending_key: str
    title: str
    summary: str
    category: str


class UnlockedCharacterCard(BaseModel):
    id: str
    name: str
    role: str
    goal: str
    hidden_truth: str


class CollectedClue(BaseModel):
    id: str
    title: str
    episode_number: int
    choice_label: str


class ClueProgress(BaseModel):
    collected: int = Field(ge=0)
    total: int = Field(ge=0)


class StoryStateData(BaseModel):
    public_id: str
    status: str
    metrics: list[MetricState]
    episodes: list[EpisodeState]
    last_sequence: int = Field(ge=0)
    recent_state_changes: list[StoryStateChangeData]
    latest_narration: LatestNarration | None = None
    reached_ending: ReachedEnding | None = None
    unlocked_character_cards: list[UnlockedCharacterCard] | None = None
    collected_clues: list[CollectedClue] | None = None
    clue_progress: ClueProgress | None = None


class StoryListData(BaseModel):
    items: list[StorySummary]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)


class StoryCreatedResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryCreatedData


class StoryDetailResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryDetailData


class StoryStateResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryStateData


class ForkStoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_episode: int = Field(ge=1, le=5)


class ForkStoryData(BaseModel):
    public_id: str
    source_public_id: str
    from_episode: int = Field(ge=1, le=5)
    replayed_choices: int = Field(ge=0)
    copied_narrations: int = Field(ge=0)
    status: str
    title: str
    episode_count: int = Field(ge=1, le=5)
    metrics: list[MetricState]
    episodes: list[EpisodeState]
    last_sequence: int = Field(ge=0)


class ForkStoryResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: ForkStoryData


class StoryListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryListData


class PlayChoiceRequest(BaseModel):
    """One player action. ``extra="forbid"`` so a typo'd field is a 422, not a silent no-op."""

    model_config = ConfigDict(extra="forbid")

    choice_key: str = Field(min_length=1, max_length=64)


class PlayOutcomeData(BaseModel):
    """What one accepted choice did, in the order the client should show it."""

    public_id: str
    status: str
    episode_number: int = Field(ge=1, le=5)
    next_episode_number: int | None = Field(default=None, ge=1, le=5)
    metrics: list[MetricState]
    ending_key: str | None = None
    sequence: int = Field(ge=0)


class PlayOutcomeResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: PlayOutcomeData


class StoryExportData(BaseModel):
    public_id: str
    status: str
    blueprint: dict[str, Any]
    ending: ReachedEnding | None = None
    unlocked_character_cards: list[UnlockedCharacterCard] | None = None


class StoryExportResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: StoryExportData
