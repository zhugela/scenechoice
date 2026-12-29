"""SceneChoice's shared business error codes.

Codes follow ``HTTP status x 100 + sequence`` (for example ``40902`` is
``409`` with sequence ``02``), so a code can be read as an HTTP status without
looking at the mapping module.
"""


class AppError(Exception):
    """可安全返回给客户端的业务异常。"""

    def __init__(
        self,
        message: str,
        *,
        code: int,
        status_code: int,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.headers = headers


# A client exceeded one of the configured per-instance request windows.
RATE_LIMITED = 42901


# The story archive does not exist.
STORY_NOT_FOUND = 40401

# The requested official story preset does not exist.
STORY_PRESET_NOT_FOUND = 40403

# The requested sequence has no narratable player event: it is out of range,
# belongs to another story, or is a generated/system event (for example the
# ``story_created`` row written at import).
NARRATION_EVENT_NOT_FOUND = 40402

# The submitted choice does not belong to the episode being played.
PLAY_CHOICE_NOT_IN_EPISODE = 40001

# The story has already reached an ending and accepts no further choices.
STORY_FINISHED = 40901

# The stored archive was produced by a blueprint contract this server does not
# support. The request is valid, so this is a conflict rather than a 4xx input
# error.
STORY_VERSION_UNSUPPORTED = 40902

# The same Idempotency-Key was presented with a different request body. The
# original response belongs to the original payload, so replaying it would be
# wrong and accepting the new payload would double-charge the model.
IDEMPOTENCY_KEY_REUSED = 40903

# Another request with the same Idempotency-Key is still generating. The
# client should wait and retry rather than start a second generation.
IDEMPOTENCY_IN_PROGRESS = 40904

# The requested fork point is outside the story or the source archive has not
# deterministically completed every episode before that point.
STORY_FORK_POINT_INVALID = 40905

# The blueprint passed reachability validation, so an unmatched end state means
# the archive was changed outside the API: a server-side fault.
NO_MATCHING_ENDING = 50001

# Defensive net for a future play-engine failure without a specific mapping.
PLAY_ADVANCE_FALLBACK = 50002

# Stored JSON columns cannot be rebuilt into a blueprint. Only a write outside
# the API can cause this, so it is a server-side fault.
STORY_ARCHIVE_CORRUPTED = 50003

# The model replied, but what came back could not become a storable blueprint.
# Used both by the planner path and by storage validation so the client sees one
# code regardless of which stage rejected the output.
STORY_PLAN_INVALID = 42201

# The model produced narration text that failed every repair attempt (Markdown
# code fence, JSON body, or a length outside the 120..400-character window).
# Nothing was written, so the client may retry the same event later.
NARRATION_REJECTED = 42202

# The provider is reachable but is not currently able to serve the request
# (5xx, timeout, rate limit, or no status at all).
STORY_MODEL_UNAVAILABLE = 50201

# The provider rejected our request itself: retrying the same payload cannot
# help.
STORY_MODEL_REQUEST_REJECTED = 50202

# The provider answered below 400 but the status was not the expected success
# code, so the reply does not match the protocol we implemented.
STORY_MODEL_PROTOCOL_ERROR = 50204

# No API key is configured for this deployment.
STORY_MODEL_NOT_CONFIGURED = 50301

# The provider rejected our credentials.
STORY_MODEL_CREDENTIALS_REJECTED = 50302

# The provider account is out of balance, so no retry can succeed until it is
# topped up.
STORY_MODEL_INSUFFICIENT_BALANCE = 50303
