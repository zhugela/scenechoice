"""Deterministically fork a persisted story into a parallel replay archive."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Character,
    Episode,
    Narration,
    StateChangeEntityType,
    StateChangeEventType,
    Story,
    StoryStateChange,
)
from app.schemas.story_blueprint import StoryBlueprint
from app.services.play_engine import PlayError, advance_story
from app.services.story_store import (
    BlueprintCorruptedError,
    BlueprintStorageError,
    BlueprintVersionError,
    _start_outer_transaction,
    load_blueprint,
    save_blueprint,
)


class StoryForkSourceNotFound(LookupError):
    """The requested source archive does not exist."""


class StoryForkPointError(ValueError):
    """The source archive lacks a safe, deterministic prefix to replay."""


@dataclass(frozen=True)
class ForkResult:
    public_id: str
    source_public_id: str
    from_episode: int
    replayed_choices: int
    copied_narrations: int
    status: str
    title: str
    episode_count: int
    metrics: list[tuple[str, int]]
    episodes: list[tuple[int, str]]
    last_sequence: int


def _choice_prefix(
    blueprint: StoryBlueprint,
    choices: list[StoryStateChange],
    from_episode: int,
) -> list[StoryStateChange]:
    prefix_count = from_episode - 1
    prefix = choices[:prefix_count]
    if len(prefix) != prefix_count:
        raise StoryForkPointError(
            f"source archive has not completed episodes 1..{prefix_count}"
        )

    for expected_episode, change in enumerate(prefix, start=1):
        after_state = change.after_state
        if not isinstance(change.entity_key, str) or not change.entity_key:
            raise StoryForkPointError("source choice event has an invalid choice key")
        if not isinstance(after_state, dict) or type(after_state.get("episode")) is not int:
            raise StoryForkPointError("source choice event has an invalid episode payload")
        if after_state["episode"] != expected_episode:
            raise StoryForkPointError("source choice events are not a complete ordered prefix")
        episode = blueprint.episodes[expected_episode - 1]
        if change.entity_key not in {choice.id for choice in episode.choices}:
            raise StoryForkPointError("source choice event does not belong to its episode")
    return prefix


def _load_source_prefix(
    session: Session,
    source_public_id: str,
    blueprint: StoryBlueprint,
    from_episode: int,
) -> tuple[Story, list[StoryStateChange], dict[int, Narration]]:
    source_story = session.scalar(
        select(Story).where(Story.public_id == source_public_id)
    )
    if source_story is None:
        raise StoryForkSourceNotFound(source_public_id)

    choices = list(
        session.scalars(
            select(StoryStateChange)
            .where(
                StoryStateChange.story_id == source_story.id,
                StoryStateChange.entity_type == StateChangeEntityType.CHOICE.value,
                StoryStateChange.event_type == StateChangeEventType.CHOICE_SELECTED.value,
            )
            .order_by(StoryStateChange.sequence.asc())
        )
    )
    prefix = _choice_prefix(blueprint, choices, from_episode)
    if not prefix:
        return source_story, prefix, {}

    anchors = [change.sequence for change in prefix]
    narrations = {
        narration.sequence: narration
        for narration in session.scalars(
            select(Narration).where(
                Narration.story_id == source_story.id,
                Narration.sequence.in_(anchors),
            )
        )
    }
    return source_story, prefix, narrations


def _load_result_story(session: Session, public_id: str) -> Story:
    story = session.scalar(
        select(Story)
        .where(Story.public_id == public_id)
        .options(
            selectinload(Story.metrics),
            selectinload(Story.episodes),
        )
    )
    if story is None:
        raise StoryForkPointError("forked story disappeared before commit")
    return story


def fork_story(
    session: Session,
    source_public_id: str,
    from_episode: int,
) -> ForkResult:
    """Create a replayed prefix in one outer transaction, without model calls."""
    blueprint = load_blueprint(session, source_public_id)
    if blueprint is None:
        raise StoryForkSourceNotFound(source_public_id)
    if not 1 <= from_episode <= blueprint.episode_count:
        raise StoryForkPointError("from_episode is outside the source story")

    source_story, prefix, source_narrations = _load_source_prefix(
        session, source_public_id, blueprint, from_episode
    )

    _start_outer_transaction(session)
    connection = session.connection()
    inner = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        forked_story = save_blueprint(inner, blueprint)
        for change in prefix:
            advance_story(inner, forked_story.public_id, change.entity_key)

        new_choice_rows = list(
            inner.scalars(
                select(StoryStateChange)
                .where(
                    StoryStateChange.story_id == forked_story.id,
                    StoryStateChange.entity_type == StateChangeEntityType.CHOICE.value,
                    StoryStateChange.event_type == StateChangeEventType.CHOICE_SELECTED.value,
                )
                .order_by(StoryStateChange.sequence.asc())
            )
        )
        if len(new_choice_rows) != len(prefix):
            raise StoryForkPointError("fork replay did not produce the expected choices")
        new_last_sequence = inner.scalar(
            select(func.max(StoryStateChange.sequence)).where(
                StoryStateChange.story_id == forked_story.id
            )
        ) or 0
        for source_change, fork_change in zip(prefix, new_choice_rows, strict=True):
            if fork_change.sequence > new_last_sequence:
                raise StoryForkPointError("fork choice anchor is outside the new timeline")
            narration = source_narrations.get(source_change.sequence)
            if narration is not None:
                inner.add(
                    Narration(
                        story_id=forked_story.id,
                        sequence=fork_change.sequence,
                        text=narration.text,
                        model=narration.model,
                        prompt_tokens=narration.prompt_tokens,
                        completion_tokens=narration.completion_tokens,
                    )
                )
        inner.flush()
        # Release the inner savepoint so copied rows remain inside the caller's
        # outer transaction. The outer session still owns the only durable
        # commit and can roll back the entire fork if anything below fails.
        inner.commit()

        result_story = _load_result_story(inner, forked_story.public_id)
        last_sequence = inner.scalar(
            select(func.max(StoryStateChange.sequence)).where(
                StoryStateChange.story_id == result_story.id
            )
        ) or 0
        result = ForkResult(
            public_id=result_story.public_id,
            source_public_id=source_public_id,
            from_episode=from_episode,
            replayed_choices=len(prefix),
            copied_narrations=sum(
                1 for change in prefix if change.sequence in source_narrations
            ),
            status=result_story.status,
            title=result_story.title,
            episode_count=result_story.episode_count,
            metrics=[(metric.key, metric.current_value) for metric in result_story.metrics],
            episodes=[(episode.number, episode.status) for episode in result_story.episodes],
            last_sequence=int(last_sequence),
        )
        inner.close()
        session.commit()
        return result
    except Exception:
        inner.rollback()
        inner.close()
        session.rollback()
        raise
