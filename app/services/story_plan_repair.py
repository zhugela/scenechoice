from dataclasses import dataclass
from typing import Callable
from app.schemas.story_blueprint import StoryBlueprint
from app.services.path_simulator import check_story_blueprint
from app.services.story_planner import StoryPlanner, StoryPlanningError
from app.prompts.story_planning import initial_messages, repair_messages
from pydantic import ValidationError

@dataclass(frozen=True)
class StoryPlanRepairResult:
    before_check: object
    after_check: object
    repaired_blueprint: StoryBlueprint

async def repair_story_blueprint(blueprint: StoryBlueprint, planner_factory: Callable[[], StoryPlanner]) -> StoryPlanRepairResult:
    before = check_story_blueprint(blueprint)
    if before.is_structurally_valid and before.is_playable_complete:
        return StoryPlanRepairResult(before, before, blueprint)
    planner = planner_factory()
    issues = list(before.validator_issues)
    if before.dead_end_count: issues.append(f"dead ends: {before.dead_end_count}")
    issues.extend(f"unreachable ending: {item}" for item in before.unreachable_ending_ids)
    last = ""
    for attempt in range(1, 3):
        messages = repair_messages(initial_messages(blueprint.episode_count), last or blueprint.model_dump_json(), issues)
        reply = await planner.client.complete(messages)
        last = reply.content
        try:
            repaired = StoryBlueprint.model_validate_json(last)
            after = check_story_blueprint(repaired)
            if after.is_structurally_valid and after.is_playable_complete:
                return StoryPlanRepairResult(before, after, repaired)
        except ValidationError:
            pass
    raise StoryPlanningError("story blueprint failed repair", attempts=2, issues=issues)
