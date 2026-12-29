from dataclasses import dataclass
from typing import Callable
from app.schemas.story_blueprint import StoryBlueprint
from app.services.path_simulator import check_story_blueprint
from app.services.story_planner import StoryPlanner, StoryPlanningError

@dataclass(frozen=True)
class StoryPlanRepairResult:
    before_check: object
    after_check: object
    repaired_blueprint: StoryBlueprint

async def repair_story_blueprint(blueprint: StoryBlueprint, planner_factory: Callable[[], StoryPlanner]) -> StoryPlanRepairResult:
    before = check_story_blueprint(blueprint)
    if before.is_structurally_valid and before.is_playable_complete:
        return StoryPlanRepairResult(before, before, blueprint)
    raise StoryPlanningError("story plan repair is not available", attempts=0, issues=before.validator_issues)
