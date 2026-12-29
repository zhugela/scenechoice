from fastapi import APIRouter, Depends

from app.clients.deepseek import DeepSeekClientError
from app.dependencies import get_story_planner, rate_limit_story_create
from app.errors import AppError, STORY_PLAN_INVALID
from app.schemas.response import ApiResponse
from app.schemas.story_blueprint import (
    CreateStoryPlanRequest,
    StoryPlanMeta,
    StoryPlanPreviewData,
    StoryPlanPreviewResponse,
)
from app.schemas.story_check import (
    CheckStoryPlanData,
    CheckStoryPlanRequest,
    CheckStoryPlanResponse,
    RepairStoryPlanRequest, RepairStoryPlanResponse, RepairStoryPlanData,
    DeadEndSample,
    MetricCoverageSummary,
    PathStep,
    ReachableEndingSummary,
)
from app.services.provider_errors import (
    STORY_MODEL_502_DESCRIPTION,
    STORY_MODEL_503_DESCRIPTION,
    provider_error_to_app_error,
)
from app.services.story_planner import StoryPlanner, StoryPlanningError
from app.services.path_simulator import check_story_blueprint
from app.services.story_plan_repair import repair_story_blueprint


router = APIRouter(prefix="/api/story-plans", tags=["story-plans"])


@router.post(
    "/check",
    response_model=CheckStoryPlanResponse,
    summary="Check every playable path in a story blueprint",
)
def _to_check_data(result) -> CheckStoryPlanData:
    simulation = result.simulation
    return CheckStoryPlanData(is_structurally_valid=result.is_structurally_valid, is_playable_complete=result.is_playable_complete, validator_issues=result.validator_issues, total_paths=simulation.total_paths, dead_end_count=simulation.dead_end_count, dead_end_samples=[DeadEndSample(sample_path=[PathStep(episode_number=step.episode_number, choice_id=step.choice_id, choice_text=step.choice_text) for step in sample.sample_path], final_metrics=sample.final_metrics) for sample in simulation.dead_end_samples], reachable_endings=[ReachableEndingSummary(ending_id=x.ending_id, hit_count=x.hit_count, hit_rate=x.hit_rate, sample_path=[PathStep(episode_number=step.episode_number, choice_id=step.choice_id, choice_text=step.choice_text) for step in x.sample_path], final_metrics=x.final_metrics) for x in simulation.reachable_endings], unreachable_ending_ids=simulation.unreachable_ending_ids, metric_coverage={k: MetricCoverageSummary(min_reached=v.min_reached, max_reached=v.max_reached, span=v.span) for k,v in simulation.metric_coverage.items()})

def check_story_plan(request: CheckStoryPlanRequest) -> CheckStoryPlanResponse:
    result = check_story_blueprint(request.blueprint)
    simulation = result.simulation
    return CheckStoryPlanResponse(
        data=CheckStoryPlanData(
            is_structurally_valid=result.is_structurally_valid,
            is_playable_complete=result.is_playable_complete,
            validator_issues=result.validator_issues,
            total_paths=simulation.total_paths,
            dead_end_count=simulation.dead_end_count,
            dead_end_samples=[
                DeadEndSample(
                    sample_path=[
                        PathStep(
                            episode_number=step.episode_number,
                            choice_id=step.choice_id,
                            choice_text=step.choice_text,
                        )
                        for step in sample.sample_path
                    ],
                    final_metrics=sample.final_metrics,
                )
                for sample in simulation.dead_end_samples
            ],
            reachable_endings=[
                ReachableEndingSummary(
                    ending_id=summary.ending_id,
                    hit_count=summary.hit_count,
                    hit_rate=summary.hit_rate,
                    sample_path=[
                        PathStep(
                            episode_number=step.episode_number,
                            choice_id=step.choice_id,
                            choice_text=step.choice_text,
                        )
                        for step in summary.sample_path
                    ],
                    final_metrics=summary.final_metrics,
                )
                for summary in simulation.reachable_endings
            ],
            unreachable_ending_ids=simulation.unreachable_ending_ids,
            metric_coverage={
                metric_id: MetricCoverageSummary(
                    min_reached=coverage.min_reached,
                    max_reached=coverage.max_reached,
                    span=coverage.span,
                )
                for metric_id, coverage in simulation.metric_coverage.items()
            },
        )
    )


@router.post(
    "/preview",
    response_model=StoryPlanPreviewResponse,
    summary="Generate a validated interactive-story blueprint",
    description="Generate a complete 3- or 5-episode blueprint without saving it.",
    responses={
        400: {"model": ApiResponse, "description": "Story model rejected the request"},
        422: {"model": ApiResponse, "description": "Invalid request or blueprint generation failure"},
        502: {
            "model": ApiResponse,
            "description": STORY_MODEL_502_DESCRIPTION,
        },
        503: {
            "model": ApiResponse,
            "description": STORY_MODEL_503_DESCRIPTION,
        },
    },
)
async def preview_story_plan(
    request: CreateStoryPlanRequest,
    _: None = Depends(rate_limit_story_create),
    planner: StoryPlanner = Depends(get_story_planner),
) -> StoryPlanPreviewResponse:
    try:
        result = await planner.plan(request.inspiration, request.episode_count)
    except DeepSeekClientError as exc:
        raise provider_error_to_app_error(exc) from exc
    except StoryPlanningError as exc:
        raise AppError(
            "unable to create a valid story plan",
            code=STORY_PLAN_INVALID,
            status_code=422,
        ) from exc
    return StoryPlanPreviewResponse(
        data=StoryPlanPreviewData(
            blueprint=result.blueprint,
            meta=StoryPlanMeta(
                attempts=result.attempts,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                duration_ms=result.duration_ms,
            ),
        )
    )


@router.post('/repair', response_model=RepairStoryPlanResponse, dependencies=[Depends(rate_limit_story_create)])
async def repair_story_plan(request: RepairStoryPlanRequest, planner: StoryPlanner = Depends(get_story_planner)):
    result = await repair_story_blueprint(request.blueprint, lambda: planner)
    return RepairStoryPlanResponse(data=RepairStoryPlanData(before_check=_to_check_data(result.before_check), after_check=_to_check_data(result.after_check), repaired_blueprint=result.repaired_blueprint))





