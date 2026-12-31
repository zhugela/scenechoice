"""Serve the narration of one player event.

The first request for an event generates and stores the text; every later
request replays the stored row without calling the provider. This route only
translates failures and assembles the response — :mod:`app.services.narrator`
owns the cache, the repair loop, and the transaction.

One play action writes several player-event rows, all narrated by one text.
The request may use any of their sequences; the response returns the turn
anchor (the ``choice_selected`` sequence), so clients learn the single value
that addresses that turn.
"""

from typing import ClassVar, Literal

from fastapi import APIRouter, Depends, Header
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.blueprint_contract import BLUEPRINT_VERSION, version_is_supported
from app.models import Story, StoryStateChange
from app.models.enums import StateChangeSource

from app.clients.deepseek import DeepSeekClient, DeepSeekClientError
from app.config import get_settings
from app.dependencies import (
    DEEPSEEK_API_KEY_HEADER,
    get_db_session,
    rate_limit_narration,
    resolve_deepseek_api_key,
)
from app.errors import (
    AppError,
    NARRATION_EVENT_NOT_FOUND,
    NARRATION_REJECTED,
    STORY_NOT_FOUND,
    STORY_VERSION_UNSUPPORTED,
)
from app.schemas.response import ApiResponse
from app.services.narrator import (
    CompletionClient,
    NarrationEventNotFound,
    NarrationRejected,
    NarrationStoryNotFound,
    generate,
)
from app.services.provider_errors import (
    STORY_MODEL_502_DESCRIPTION,
    STORY_MODEL_503_DESCRIPTION,
    provider_error_to_app_error,
)
from app.services.story_store import BlueprintVersionError


class NoStoreRoute(APIRoute):
    """Route class marking endpoints whose responses must never be HTTP-cached."""

    response_headers: ClassVar[dict[str, str]] = {"Cache-Control": "no-store"}


router = APIRouter(
    prefix="/api/stories",
    tags=["narrations"],
    route_class=NoStoreRoute,
)


# Descriptions are built from the shared constants so the documented code and
# the returned code are one fact, and the digits exist only in ``app/errors.py``.
NARRATION_404_DESCRIPTION = (
    f"Story not found ({STORY_NOT_FOUND}) or the event has no narration "
    f"({NARRATION_EVENT_NOT_FOUND})"
)
NARRATION_409_DESCRIPTION = (
    "Story archive uses an unsupported blueprint version "
    f"({STORY_VERSION_UNSUPPORTED})"
)
NARRATION_422_DESCRIPTION = (
    "Narration failed validation after 3 attempts "
    f"({NARRATION_REJECTED})"
)


class NarrationData(BaseModel):
    public_id: str
    # The turn anchor (this turn's ``choice_selected`` sequence), not
    # necessarily the sequence the caller used to ask for the narration.
    sequence: int = Field(ge=1)
    text: str
    model: str


class NarrationResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: NarrationData


class ActionRequest(BaseModel):
    mode: Literal["do", "say", "story", "see"]
    text: str = Field(min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def require_visible_text(cls, value: str) -> str:
        """Reject whitespace-only actions and keep prompt input normalized."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("text must contain visible characters")
        return cleaned


def get_narration_client(
    x_deepseek_api_key: str | None = Header(default=None, alias=DEEPSEEK_API_KEY_HEADER),
) -> CompletionClient:
    """Build the provider client, or fail with the shared not-configured code."""
    settings = get_settings()
    api_key = resolve_deepseek_api_key(x_deepseek_api_key)
    return DeepSeekClient(
        api_key=api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
        timeout=settings.deepseek_timeout_seconds,
        max_tokens=settings.deepseek_max_tokens,
    )


NARRATION_ERRORS = {
    404: {"model": ApiResponse, "description": NARRATION_404_DESCRIPTION},
    409: {"model": ApiResponse, "description": NARRATION_409_DESCRIPTION},
    422: {"model": ApiResponse, "description": NARRATION_422_DESCRIPTION},
    502: {"model": ApiResponse, "description": STORY_MODEL_502_DESCRIPTION},
    503: {"model": ApiResponse, "description": STORY_MODEL_503_DESCRIPTION},
}


@router.post(
    "/{public_id}/narrations/{sequence}",
    response_model=NarrationResponse,
    summary="Generate or replay the narration of one turn",
    operation_id="generate_or_replay_narration",
    responses=NARRATION_ERRORS,
)
@router.get(
    "/{public_id}/narrations/{sequence}",
    response_model=NarrationResponse,
    summary="Legacy narration request (may generate text). Use POST instead.",
    operation_id="get_narration_legacy",
    responses=NARRATION_ERRORS,
    deprecated=True,
)
async def get_narration(
    public_id: str,
    sequence: int,
    _: None = Depends(rate_limit_narration),
    session: Session = Depends(get_db_session),
    client: CompletionClient = Depends(get_narration_client),
) -> NarrationResponse:
    """Generate or replay the narration of one player turn.

    `POST` (primary generation or replay entry) and the legacy `deprecated`
    `GET` alias currently share this handler so both enforce the exact same
    validation, turn-anchor caching, and error-code contract.
    """
    try:
        narration = await generate(
            session,
            public_id,
            sequence,
            client=client,
        )
    except NarrationStoryNotFound as exc:
        raise AppError(
            "story not found",
            code=STORY_NOT_FOUND,
            status_code=404,
        ) from exc
    except NarrationEventNotFound as exc:
        raise AppError(
            "this event has no narration",
            code=NARRATION_EVENT_NOT_FOUND,
            status_code=404,
        ) from exc
    except BlueprintVersionError as exc:
        raise AppError(
            f"this story archive uses blueprint version {exc.stored}; "
            f"this server supports version {exc.supported}",
            code=STORY_VERSION_UNSUPPORTED,
            status_code=409,
        ) from exc
    except NarrationRejected as exc:
        raise AppError(
            "narration failed validation after 3 attempts",
            code=NARRATION_REJECTED,
            status_code=422,
        ) from exc
    except DeepSeekClientError as exc:
        raise provider_error_to_app_error(exc) from exc

    return NarrationResponse(
        data=NarrationData(
            public_id=public_id,
            sequence=narration.sequence,
            text=narration.text,
            model=narration.model,
        )
    )


@router.post(
    "/{public_id}/actions",
    response_model=NarrationResponse,
    responses=NARRATION_ERRORS,
)
async def create_action(
    public_id: str,
    request: ActionRequest,
    _: None = Depends(rate_limit_narration),
    session: Session = Depends(get_db_session),
    client: CompletionClient = Depends(get_narration_client),
) -> NarrationResponse:
    """Persist a free-form player action by narrating the current player turn."""
    story = session.scalar(select(Story).where(Story.public_id == public_id))
    if story is None:
        raise AppError("story not found", code=STORY_NOT_FOUND, status_code=404)
    if story.status == "completed":
        raise AppError(
            "story has no actionable turn",
            code=NARRATION_EVENT_NOT_FOUND,
            status_code=404,
        )
    if not version_is_supported(story.blueprint_version):
        raise AppError(
            f"this story archive uses blueprint version {story.blueprint_version}; "
            f"this server supports version {BLUEPRINT_VERSION}",
            code=STORY_VERSION_UNSUPPORTED,
            status_code=409,
        )
    last_sequence = session.scalar(
        select(func.max(StoryStateChange.sequence)).where(
            StoryStateChange.story_id == story.id,
        )
    )
    sequence = int(last_sequence or 0) + 1
    latest_choice = session.scalar(
        select(StoryStateChange)
        .where(
            StoryStateChange.story_id == story.id,
            StoryStateChange.event_type == "choice_selected",
        )
        .order_by(StoryStateChange.sequence.desc())
        .limit(1)
    )
    if latest_choice is None:
        raise AppError(
            "this story has no player turn",
            code=NARRATION_EVENT_NOT_FOUND,
            status_code=404,
        )
    session.add(
        StoryStateChange(
            story_id=story.id,
            sequence=sequence,
            entity_type="story",
            entity_key=public_id,
            event_type="player_action",
            before_state=None,
            after_state={"mode": request.mode, "text": request.text},
            source=StateChangeSource.PLAYER.value,
        )
    )
    try:
        # ``generate`` queries this event while tests and some callers use an
        # autoflush-disabled session. Flush makes it visible without committing
        # a player action that could later fail narration or version checks.
        session.flush()
        narration = await generate(session, public_id, sequence, client=client)
        session.commit()
    except BlueprintVersionError as exc:
        session.rollback()
        raise AppError(
            f"this story archive uses blueprint version {exc.stored}; "
            f"this server supports version {exc.supported}",
            code=STORY_VERSION_UNSUPPORTED,
            status_code=409,
        ) from exc
    except (NarrationStoryNotFound, NarrationEventNotFound) as exc:
        session.rollback()
        raise AppError(
            "this story has no narratable player turn",
            code=NARRATION_EVENT_NOT_FOUND,
            status_code=404,
        ) from exc
    except NarrationRejected as exc:
        session.rollback()
        raise AppError(
            "narration failed validation after 3 attempts",
            code=NARRATION_REJECTED,
            status_code=422,
        ) from exc
    except DeepSeekClientError as exc:
        session.rollback()
        raise provider_error_to_app_error(exc) from exc
    return NarrationResponse(
        data=NarrationData(
            public_id=public_id,
            sequence=narration.sequence,
            text=narration.text,
            model=narration.model,
        )
    )
