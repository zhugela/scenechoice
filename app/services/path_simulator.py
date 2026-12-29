"""Deterministic full-path simulation for interactive story blueprints."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from app.schemas.story_blueprint import StoryBlueprint
from app.services.blueprint_validator import BlueprintValidator
from app.services.conditions import clamp_metric, conditions_all_match

DEFAULT_MAX_PATHS = 1024
DEFAULT_MAX_DEAD_END_SAMPLES = 5


class PathSimulationLimitError(ValueError):
    """Raised before traversal when a blueprint would exceed the path budget."""


@dataclass(frozen=True)
class PathStepResult:
    episode_number: int
    choice_id: str
    choice_text: str


@dataclass(frozen=True)
class DeadEndSampleResult:
    sample_path: list[PathStepResult]
    final_metrics: dict[str, int]


@dataclass(frozen=True)
class ReachableEndingResult:
    ending_id: str
    hit_count: int
    hit_rate: float
    sample_path: list[PathStepResult]
    final_metrics: dict[str, int]


@dataclass(frozen=True)
class MetricCoverageResult:
    min_reached: int
    max_reached: int
    span: int


@dataclass(frozen=True)
class PathSimulationResult:
    total_paths: int
    dead_end_count: int
    dead_end_samples: list[DeadEndSampleResult]
    reachable_endings: list[ReachableEndingResult]
    unreachable_ending_ids: list[str]
    metric_coverage: dict[str, MetricCoverageResult]


@dataclass(frozen=True)
class StoryBlueprintCheckResult:
    is_structurally_valid: bool
    is_playable_complete: bool
    validator_issues: list[str]
    simulation: PathSimulationResult


def _path_count(blueprint: StoryBlueprint) -> int:
    total = 1
    for episode in blueprint.episodes:
        total *= len(episode.choices)
    return total


def _apply_choice(blueprint: StoryBlueprint, values: dict[str, int], choice) -> None:
    known_metrics = set(values)
    for effect in choice.effects:
        if effect.metric_id not in known_metrics:
            continue
        values[effect.metric_id] = clamp_metric(
            values[effect.metric_id] + effect.delta
        )


def simulate_blueprint_paths(
    blueprint: StoryBlueprint,
    *,
    max_paths: int = DEFAULT_MAX_PATHS,
    max_dead_end_samples: int = DEFAULT_MAX_DEAD_END_SAMPLES,
) -> PathSimulationResult:
    """Enumerate every choice path and classify its deterministic endpoint."""
    total_paths = _path_count(blueprint)
    if total_paths > max_paths:
        raise PathSimulationLimitError(
            f"blueprint has {total_paths} paths; limit is {max_paths}"
        )

    episodes = sorted(blueprint.episodes, key=lambda episode: episode.number)
    choice_paths = product(*(episode.choices for episode in episodes))
    endings = sorted(
        enumerate(blueprint.endings), key=lambda item: (item[1].priority, item[0])
    )
    ending_hits = {ending.id: 0 for ending in blueprint.endings}
    ending_samples: dict[str, tuple[list[PathStepResult], dict[str, int]]] = {}
    dead_end_samples: list[DeadEndSampleResult] = []
    metric_values = {
        metric.id: [] for metric in blueprint.metrics
    }

    for selected_choices in choice_paths:
        values = {metric.id: metric.initial_value for metric in blueprint.metrics}
        path: list[PathStepResult] = []
        for episode, choice in zip(episodes, selected_choices, strict=True):
            path.append(
                PathStepResult(
                    episode_number=episode.number,
                    choice_id=choice.id,
                    choice_text=choice.text,
                )
            )
            _apply_choice(blueprint, values, choice)

        final_metrics = dict(values)
        for metric_id, value in final_metrics.items():
            metric_values[metric_id].append(value)

        matched_ending = next(
            (
                ending
                for _, ending in endings
                if conditions_all_match(ending.conditions, final_metrics)
            ),
            None,
        )
        if matched_ending is None:
            if len(dead_end_samples) < max_dead_end_samples:
                dead_end_samples.append(
                    DeadEndSampleResult(
                        sample_path=list(path),
                        final_metrics=final_metrics,
                    )
                )
            continue

        ending_hits[matched_ending.id] += 1
        ending_samples.setdefault(matched_ending.id, (list(path), final_metrics))

    reachable_endings = [
        ReachableEndingResult(
            ending_id=ending.id,
            hit_count=ending_hits[ending.id],
            hit_rate=ending_hits[ending.id] / total_paths,
            sample_path=ending_samples[ending.id][0],
            final_metrics=ending_samples[ending.id][1],
        )
        for _, ending in endings
        if ending_hits[ending.id] > 0
    ]
    metric_coverage = {
        metric_id: MetricCoverageResult(
            min_reached=min(values),
            max_reached=max(values),
            span=max(values) - min(values),
        )
        for metric_id, values in metric_values.items()
        if values
    }
    return PathSimulationResult(
        total_paths=total_paths,
        dead_end_count=total_paths - sum(ending_hits.values()),
        dead_end_samples=dead_end_samples,
        reachable_endings=reachable_endings,
        unreachable_ending_ids=[
            ending.id for ending in blueprint.endings if ending_hits[ending.id] == 0
        ],
        metric_coverage=metric_coverage,
    )


def check_story_blueprint(blueprint: StoryBlueprint) -> StoryBlueprintCheckResult:
    """Combine static blueprint validation with deterministic path simulation."""
    validator_issues = [
        issue.as_prompt_line() for issue in BlueprintValidator().validate(blueprint)
    ]
    simulation = simulate_blueprint_paths(blueprint)
    is_structurally_valid = not validator_issues
    return StoryBlueprintCheckResult(
        is_structurally_valid=is_structurally_valid,
        is_playable_complete=(
            is_structurally_valid
            and simulation.dead_end_count == 0
            and not simulation.unreachable_ending_ids
        ),
        validator_issues=validator_issues,
        simulation=simulation,
    )
