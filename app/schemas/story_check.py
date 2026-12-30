"""HTTP contracts for deterministic story-plan playability checks."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.story_blueprint import StoryBlueprint


class StrictCheckModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckStoryPlanRequest(StrictCheckModel):
    blueprint: StoryBlueprint


class PathStep(StrictCheckModel):
    episode_number: int = Field(ge=1, le=5)
    choice_id: str
    choice_text: str


class DeadEndSample(StrictCheckModel):
    sample_path: list[PathStep]
    final_metrics: dict[str, int]


class ReachableEndingSummary(StrictCheckModel):
    ending_id: str
    hit_count: int = Field(ge=0)
    hit_rate: float = Field(ge=0, le=1)
    sample_path: list[PathStep]
    final_metrics: dict[str, int]


class MetricCoverageSummary(StrictCheckModel):
    min_reached: int
    max_reached: int
    span: int = Field(ge=0)


class CheckStoryPlanData(StrictCheckModel):
    is_structurally_valid: bool
    is_playable_complete: bool
    validator_issues: list[str]
    total_paths: int = Field(ge=0)
    dead_end_count: int = Field(ge=0)
    dead_end_samples: list[DeadEndSample]
    reachable_endings: list[ReachableEndingSummary]
    unreachable_ending_ids: list[str]
    metric_coverage: dict[str, MetricCoverageSummary]


class CheckStoryPlanResponse(StrictCheckModel):
    code: int = 0
    message: str = "ok"
    data: CheckStoryPlanData


class RepairStoryPlanRequest(StrictCheckModel):
    blueprint: StoryBlueprint

class RepairStoryPlanData(StrictCheckModel):
    before_check: CheckStoryPlanData
    after_check: CheckStoryPlanData
    repaired_blueprint: StoryBlueprint

class RepairStoryPlanResponse(StrictCheckModel):
    code: int = 0
    message: str = "ok"
    data: RepairStoryPlanData
