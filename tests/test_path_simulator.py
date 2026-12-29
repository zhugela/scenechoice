"""Unit and HTTP contract tests for deterministic path simulation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.story_blueprint import StoryBlueprint
from app.services.conditions import clamp_metric, conditions_all_match
from app.services.path_simulator import (
    PathSimulationLimitError,
    check_story_blueprint,
    simulate_blueprint_paths,
)
from tests.blueprint_factory import valid_blueprint_data


def _blueprint(episode_count: int = 3) -> StoryBlueprint:
    return StoryBlueprint.model_validate(valid_blueprint_data(episode_count))


def _replay_sample(blueprint: StoryBlueprint, sample) -> dict[str, int]:
    values = {metric.id: metric.initial_value for metric in blueprint.metrics}
    episodes = {episode.number: episode for episode in blueprint.episodes}
    for step in sample:
        episode = episodes[step.episode_number]
        choice = next(choice for choice in episode.choices if choice.id == step.choice_id)
        for effect in choice.effects:
            if effect.metric_id in values:
                values[effect.metric_id] = clamp_metric(
                    values[effect.metric_id] + effect.delta
                )
    return values


@pytest.mark.parametrize(
    ("episode_count", "expected_paths", "expected_coverage"),
    [
        (3, 8, {"reputation": (26, 86, 60), "mindset": (35, 50, 15)}),
        (5, 32, {"reputation": (10, 100, 90), "mindset": (25, 50, 25)}),
    ],
)
def test_simulates_all_paths_and_replays_each_ending_sample(
    episode_count: int,
    expected_paths: int,
    expected_coverage: dict[str, tuple[int, int, int]],
) -> None:
    blueprint = _blueprint(episode_count)

    result = check_story_blueprint(blueprint)

    simulation = result.simulation
    assert simulation.total_paths == expected_paths
    assert sum(item.hit_count for item in simulation.reachable_endings) + simulation.dead_end_count == expected_paths
    assert simulation.dead_end_count == 0
    assert result.is_structurally_valid is True
    assert result.is_playable_complete is True
    assert {
        key: (value.min_reached, value.max_reached, value.span)
        for key, value in simulation.metric_coverage.items()
    } == expected_coverage

    endings = {ending.id: ending for ending in blueprint.endings}
    for summary in simulation.reachable_endings:
        final_metrics = _replay_sample(blueprint, summary.sample_path)
        assert final_metrics == summary.final_metrics
        assert conditions_all_match(endings[summary.ending_id].conditions, final_metrics)
        assert summary.hit_rate == pytest.approx(summary.hit_count / expected_paths)


def test_unreachable_numeric_ending_is_detected_even_when_static_rule_is_reachable() -> None:
    data = valid_blueprint_data()
    data["endings"][2]["id"] = "numeric_fake"
    data["endings"][2]["conditions"] = [
        {"metric_id": "reputation", "operator": "eq", "value": 31}
    ]
    data["endings"][2]["category"] = "mixed"
    blueprint = StoryBlueprint.model_validate(data)

    result = check_story_blueprint(blueprint)

    assert result.is_structurally_valid is True
    assert result.simulation.unreachable_ending_ids == ["numeric_fake"]
    assert result.is_playable_complete is False


def test_priority_masks_lower_priority_ending_and_same_priority_uses_blueprint_index() -> None:
    data = valid_blueprint_data()
    data["endings"][1].update(
        id="priority_winner",
        conditions=[{"metric_id": "reputation", "operator": "gt", "value": 69}],
        priority=2,
    )
    data["endings"][2].update(
        id="priority_masked",
        conditions=[{"metric_id": "reputation", "operator": "gte", "value": 70}],
        priority=3,
    )
    blueprint = StoryBlueprint.model_validate(data)

    result = check_story_blueprint(blueprint)

    assert "priority_masked" in result.simulation.unreachable_ending_ids
    assert next(
        item for item in result.simulation.reachable_endings if item.ending_id == "priority_winner"
    ).hit_count == 1

    same_priority = valid_blueprint_data()
    same_priority["endings"][1].update(
        id="first_at_same_priority",
        conditions=[{"metric_id": "reputation", "operator": "gt", "value": 69}],
        priority=2,
    )
    same_priority["endings"][2].update(
        id="second_at_same_priority",
        conditions=[{"metric_id": "reputation", "operator": "gte", "value": 70}],
        priority=2,
    )
    same_result = check_story_blueprint(StoryBlueprint.model_validate(same_priority))
    assert "second_at_same_priority" in same_result.simulation.unreachable_ending_ids


def test_dead_end_paths_include_choice_samples_and_final_metrics() -> None:
    data = valid_blueprint_data()
    data["endings"][2]["conditions"] = [
        {"metric_id": "reputation", "operator": "eq", "value": 99}
    ]
    blueprint = StoryBlueprint.model_validate(data)

    result = check_story_blueprint(blueprint)

    assert result.is_structurally_valid is True
    assert result.is_playable_complete is False
    assert result.simulation.dead_end_count > 0
    assert len(result.simulation.dead_end_samples) == 5
    sample = result.simulation.dead_end_samples[0]
    assert len(sample.sample_path) == 3
    assert sample.final_metrics == _replay_sample(blueprint, sample.sample_path)


def test_path_limit_is_checked_before_traversal() -> None:
    blueprint = _blueprint()

    with pytest.raises(PathSimulationLimitError, match="limit is 4"):
        simulate_blueprint_paths(blueprint, max_paths=4)


def test_check_endpoint_returns_results_for_invalid_static_rules_without_500() -> None:
    data = valid_blueprint_data()
    data["episodes"][0]["character_ids"] = ["anchor", "anchor"]
    data["episodes"][0]["choices"][0]["effects"][0]["metric_id"] = "unknown_metric"
    response = TestClient(create_app()).post(
        "/api/story-plans/check", json={"blueprint": data}
    )

    assert response.status_code == 200
    body = response.json()["data"]
    assert body["is_structurally_valid"] is False
    assert body["is_playable_complete"] is False
    assert body["validator_issues"]
    assert body["total_paths"] == 8


def test_check_endpoint_contract_for_healthy_and_invalid_requests() -> None:
    client = TestClient(create_app())
    healthy = client.post(
        "/api/story-plans/check", json={"blueprint": valid_blueprint_data()}
    )
    assert healthy.status_code == 200
    assert healthy.json()["data"]["is_playable_complete"] is True

    dead_end = valid_blueprint_data()
    dead_end["endings"][2]["id"] = "api_dead_end"
    dead_end["endings"][2]["conditions"] = [
        {"metric_id": "reputation", "operator": "eq", "value": 99}
    ]
    checked_dead_end = client.post(
        "/api/story-plans/check", json={"blueprint": dead_end}
    )
    assert checked_dead_end.status_code == 200
    dead_end_body = checked_dead_end.json()["data"]
    assert dead_end_body["is_playable_complete"] is False
    assert dead_end_body["dead_end_count"] > 0
    assert "api_dead_end" in dead_end_body["unreachable_ending_ids"]

    extra = client.post(
        "/api/story-plans/check",
        json={"blueprint": valid_blueprint_data(), "unexpected": True},
    )
    assert extra.status_code == 422

    invalid_shape = valid_blueprint_data()
    invalid_shape["episode_count"] = 4
    invalid = client.post(
        "/api/story-plans/check", json={"blueprint": invalid_shape}
    )
    assert invalid.status_code == 422


def test_stored_story_check_returns_report_without_character_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api import stories
    monkeypatch.setattr(stories, "load_blueprint", lambda _session, _public_id: _blueprint())
    client = TestClient(create_app())
    response = client.get("/api/stories/stored-story/check")

    assert response.status_code == 200
    body = response.json()["data"]
    assert {"is_structurally_valid", "is_playable_complete", "total_paths", "reachable_endings", "metric_coverage"} <= body.keys()
    assert "secret" not in response.text.lower()


def test_stored_story_check_returns_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api import stories
    monkeypatch.setattr(stories, "load_blueprint", lambda _session, _public_id: None)
    response = TestClient(create_app()).get("/api/stories/missing-story/check")
    assert response.status_code == 404
    assert response.json()["code"] == 40401


def test_stored_story_check_maps_unsupported_version(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api import stories
    from app.services.story_store import BlueprintVersionError

    def raise_unsupported(_session, _public_id):
        raise BlueprintVersionError(99, 1)

    monkeypatch.setattr(stories, "load_blueprint", raise_unsupported)
    response = TestClient(create_app()).get("/api/stories/version-check/check")
    assert response.status_code == 409
    assert response.json()["code"] == 40902
