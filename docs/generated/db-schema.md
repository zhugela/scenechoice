# Generated: DB Schema

> **Status: active (M2–M3 persistence schema, 9 domain tables + `alembic_version`).**
> Last refreshed: `2026-12-29` from `app.models.base.Base.metadata` and Alembic revisions `20261115_0001` through `20261123_0004`.
> Drift guard: `tests/test_migration_guard.py`, `scripts/harness_verify.py`, and `.github/workflows/ci.yml` verify `alembic upgrade head` + `alembic check` against a clean temporary SQLite database on every run.

## Source of truth & inspection command

- **ORM metadata**: `app/models/` (`app/models/base.py` `Base.metadata` with deterministic `NAMING_CONVENTION`: `pk_`, `fk_`, `uq_`, `ck_`, `ix_`).
- **Migrations**:
  1. `alembic/versions/20261115_0001_initial_domain.py` (`20261115_0001`) — creates initial 7 domain tables (`stories`, `characters`, `metrics`, `episodes`, `choices`, `endings`, `story_state_changes`).
  2. `alembic/versions/20261116_0002_add_ending_position.py` (`20261116_0002`) — adds `endings.position` (`SMALLINT NOT NULL DEFAULT 0`) and `ck_endings_position` (`position >= 0`).
  3. `alembic/versions/20261122_0003_add_idempotency_records.py` (`20261122_0003`) — creates `idempotency_records` with `uq_idempotency_records_scope_key`.
  4. `alembic/versions/20261123_0004_add_narrations.py` (`20261123_0004`) — creates `narrations` with `uq_narrations_story_sequence` and `fk_narrations_story_id_stories`.
- **SQLite runtime pragmas** (`app/db.py`): `PRAGMA foreign_keys = ON` and `PRAGMA busy_timeout = 5000` on every connection; `PRAGMA journal_mode = WAL` on file-backed databases.

To inspect `Base.metadata` and verify zero drift against Alembic migrations:

```powershell
.venv/Scripts/python.exe -c "import app.models; from app.models.base import Base; print(sorted(Base.metadata.tables))"
.venv/Scripts/python.exe scripts/harness_verify.py --base HEAD
```

---

## Table Summary (9 Domain Tables)

| # | Table | ORM Model (`app/models/`) | Introduced / Updated | Primary Key | Foreign Keys (`ON DELETE`) | Unique Constraints / Unique Indexes |
|---|---|---|---|---|---|---|
| 1 | `stories` | `Story` (`app/models/story.py`) | `20261115_0001` | `pk_stories (id)` | — | `ix_stories_public_id (public_id)` |
| 2 | `characters` | `Character` (`app/models/character.py`) | `20261115_0001` | `pk_characters (id)` | `fk_characters_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_characters_story_key (story_id, key)` |
| 3 | `metrics` | `Metric` (`app/models/metric.py`) | `20261115_0001` | `pk_metrics (id)` | `fk_metrics_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_metrics_story_key (story_id, key)` |
| 4 | `episodes` | `Episode` (`app/models/episode.py`) | `20261115_0001` | `pk_episodes (id)` | `fk_episodes_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_episodes_story_number (story_id, number)` |
| 5 | `choices` | `Choice` (`app/models/choice.py`) | `20261115_0001` | `pk_choices (id)` | `fk_choices_episode_id_episodes (episode_id -> episodes.id, CASCADE)` | `uq_choices_episode_key (episode_id, key)` |
| 6 | `endings` | `Ending` (`app/models/ending.py`) | `20261115_0001`, `20261116_0002` | `pk_endings (id)` | `fk_endings_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_endings_story_key (story_id, key)` |
| 7 | `story_state_changes` | `StoryStateChange` (`app/models/state_change.py`) | `20261115_0001` | `pk_story_state_changes (id)` | `fk_story_state_changes_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_story_state_changes_story_sequence (story_id, sequence)` |
| 8 | `idempotency_records` | `IdempotencyRecord` (`app/models/idempotency.py`) | `20261122_0003` | `pk_idempotency_records (id)` | — | `uq_idempotency_records_scope_key (scope, key)` |
| 9 | `narrations` | `Narration` (`app/models/narration.py`) | `20261123_0004` | `pk_narrations (id)` | `fk_narrations_story_id_stories (story_id -> stories.id, CASCADE)` | `uq_narrations_story_sequence (story_id, sequence)` |

> Note: Alembic also maintains its standard `alembic_version (version_num VARCHAR(32) PRIMARY KEY)` bookkeeping table in migrated databases.

---

## Detailed Table Specifications

### 1. `stories` (`app/models/story.py`)

Aggregate root representing one persisted, replayable story archive. Internal joins use integer `id`; external APIs expose UUID `public_id`.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_stories`), autoincrement |
| `public_id` | `VARCHAR(36)` | `NOT NULL` | External UUIDv4 identifier; unique index `ix_stories_public_id` |
| `title` | `VARCHAR(60)` | `NOT NULL` | Immutable story title |
| `logline` | `VARCHAR(200)` | `NOT NULL` | Immutable one-sentence premise |
| `genre` | `VARCHAR(40)` | `NOT NULL` | Immutable genre label |
| `theme` | `VARCHAR(100)` | `NOT NULL` | Immutable theme statement |
| `episode_count` | `SMALLINT` | `NOT NULL` | Checked by `ck_stories_episode_count` (`episode_count IN (3, 5)`) |
| `status` | `VARCHAR(20)` | `NOT NULL` | Checked by `ck_stories_status` (`status IN ('ready', 'in_progress', 'completed', 'abandoned')`) |
| `blueprint_version` | `INTEGER` | `NOT NULL` | Storage contract version (`BLUEPRINT_VERSION = 1`) |
| `created_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC creation timestamp |
| `updated_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC last-updated timestamp |

- **Primary Key**: `pk_stories (id)`
- **Unique Indexes**: `ix_stories_public_id (public_id)` (`unique=True`)
- **Check Constraints**:
  - `ck_stories_episode_count`: `episode_count IN (3, 5)`
  - `ck_stories_status`: `status IN ('ready', 'in_progress', 'completed', 'abandoned')`

---

### 2. `characters` (`app/models/character.py`)

Story-scoped character definitions (`2..4` per story). `secret` is never sent to narration prompts.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_characters`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `key` | `VARCHAR(40)` | `NOT NULL` | Story-scoped blueprint character id |
| `position` | `SMALLINT` | `NOT NULL` | Preserves blueprint array order (`position >= 0`) |
| `name` | `VARCHAR(30)` | `NOT NULL` | Display name |
| `role` | `VARCHAR(80)` | `NOT NULL` | Narrative role |
| `goal` | `VARCHAR(200)` | `NOT NULL` | Character motivation |
| `secret` | `VARCHAR(200)` | `NOT NULL` | Hidden character fact (redacted from narration prompts) |
| `personality` | `JSON` | `NOT NULL` | JSON `list[str]` of personality traits |

- **Primary Key**: `pk_characters (id)`
- **Foreign Keys**: `fk_characters_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_characters_story_key (story_id, key)`
- **Check Constraints**: `ck_characters_position`: `position >= 0`
- **Indexes**: `ix_characters_story_id (story_id)`

---

### 3. `metrics` (`app/models/metric.py`)

Story-scoped dynamic metrics (`2` per story, clamped to `0..100`). `current_value` is updated deterministically by `play_engine.advance_story()`.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_metrics`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `key` | `VARCHAR(40)` | `NOT NULL` | Story-scoped metric identifier |
| `position` | `SMALLINT` | `NOT NULL` | Preserves blueprint array order (`position >= 0`) |
| `name` | `VARCHAR(30)` | `NOT NULL` | Metric display name |
| `description` | `VARCHAR(150)` | `NOT NULL` | Metric description |
| `initial_value` | `SMALLINT` | `NOT NULL` | Starting value (`0..100`) |
| `low_label` | `VARCHAR(30)` | `NOT NULL` | Low-end semantic label |
| `high_label` | `VARCHAR(30)` | `NOT NULL` | High-end semantic label |
| `current_value` | `SMALLINT` | `NOT NULL` | Live mutable value (`0..100`), copied from `initial_value` at import |

- **Primary Key**: `pk_metrics (id)`
- **Foreign Keys**: `fk_metrics_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_metrics_story_key (story_id, key)`
- **Check Constraints**:
  - `ck_metrics_initial_value`: `initial_value BETWEEN 0 AND 100`
  - `ck_metrics_current_value`: `current_value BETWEEN 0 AND 100`
  - `ck_metrics_position`: `position >= 0`
- **Indexes**: `ix_metrics_story_id (story_id)`

---

### 4. `episodes` (`app/models/episode.py`)

Ordered episodes (`1..episode_count`) belonging to a story, tracking play progression (`planned` -> `in_progress` -> `completed`).

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_episodes`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `number` | `SMALLINT` | `NOT NULL` | 1-based episode index (`1..5`) |
| `objective` | `VARCHAR(200)` | `NOT NULL` | Episode objective |
| `conflict` | `VARCHAR(200)` | `NOT NULL` | Central dramatic conflict |
| `character_keys` | `JSON` | `NOT NULL` | JSON `list[str]` referencing `characters.key` |
| `required_events` | `JSON` | `NOT NULL` | JSON `list[str]` of required plot beats |
| `cliffhanger` | `VARCHAR(200)` | `NULL` | Non-final episode cliffhanger |
| `resolution` | `VARCHAR(300)` | `NULL` | Final episode resolution guidance |
| `status` | `VARCHAR(20)` | `NOT NULL` | Episode lifecycle state |

- **Primary Key**: `pk_episodes (id)`
- **Foreign Keys**: `fk_episodes_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_episodes_story_number (story_id, number)`
- **Check Constraints**:
  - `ck_episodes_number_range`: `number BETWEEN 1 AND 5`
  - `ck_episodes_status`: `status IN ('planned', 'in_progress', 'completed')`
- **Indexes**: `ix_episodes_story_id (story_id)`

---

### 5. `choices` (`app/models/choice.py`)

Player choices attached to an episode (`2` per episode), storing deterministic metric deltas in `effects`.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_choices`), autoincrement |
| `episode_id` | `INTEGER` | `NOT NULL` | FK -> `episodes.id` (`ON DELETE CASCADE`) |
| `key` | `VARCHAR(40)` | `NOT NULL` | Episode-scoped choice identifier |
| `position` | `SMALLINT` | `NOT NULL` | Preserves blueprint array order (`position >= 0`) |
| `text` | `VARCHAR(120)` | `NOT NULL` | Player-facing option label |
| `intent` | `VARCHAR(120)` | `NOT NULL` | Player intent summary |
| `consequence_hint` | `VARCHAR(200)` | `NOT NULL` | Consequence hint |
| `effects` | `JSON` | `NOT NULL` | JSON list of `{"metric_key": str, "delta": int}` |

- **Primary Key**: `pk_choices (id)`
- **Foreign Keys**: `fk_choices_episode_id_episodes (episode_id -> episodes.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_choices_episode_key (episode_id, key)`
- **Check Constraints**: `ck_choices_position`: `position >= 0`
- **Indexes**: `ix_choices_episode_id (episode_id)`

---

### 6. `endings` (`app/models/ending.py`)

Reachable story endings (`>= 3` per story). `position` (added in `20261116_0002`) preserves blueprint array order independently of rule evaluation `priority`.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_endings`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `key` | `VARCHAR(40)` | `NOT NULL` | Story-scoped ending identifier |
| `priority` | `INTEGER` | `NOT NULL` | Deterministic evaluation priority (`priority >= 1`, ascending) |
| `position` | `SMALLINT` | `NOT NULL` | Blueprint list index (`position >= 0`, server default `0` in `20261116_0002`) |
| `title` | `VARCHAR(60)` | `NOT NULL` | Ending title |
| `summary` | `VARCHAR(300)` | `NOT NULL` | Ending summary |
| `category` | `VARCHAR(10)` | `NOT NULL` | Ending category (`low`, `high`, `mixed`) |
| `conditions` | `JSON` | `NOT NULL` | JSON list of `{"metric_key": str, "operator": str, "value": int}` |

- **Primary Key**: `pk_endings (id)`
- **Foreign Keys**: `fk_endings_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_endings_story_key (story_id, key)`
- **Check Constraints**:
  - `ck_endings_category`: `category IN ('low', 'high', 'mixed')`
  - `ck_endings_priority`: `priority >= 1`
  - `ck_endings_position`: `position >= 0`
- **Indexes**: `ix_endings_story_id (story_id)`

---

### 7. `story_state_changes` (`app/models/state_change.py`)

Append-only per-story timeline of generated, player, and system state transitions (`sequence` monotonic from `1`).

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_story_state_changes`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `sequence` | `INTEGER` | `NOT NULL` | Per-story 1-based monotonic event sequence |
| `entity_type` | `VARCHAR(30)` | `NOT NULL` | Polymorphic target type (`story`, `episode`, `choice`, `metric`, `ending`) |
| `entity_key` | `VARCHAR(64)` | `NOT NULL` | Business key of the changed entity |
| `event_type` | `VARCHAR(40)` | `NOT NULL` | Transition event type (e.g. `choice_selected`, `ending_reached`) |
| `before_state` | `JSON` | `NULL` | Changed-field snapshot before transition |
| `after_state` | `JSON` | `NULL` | Changed-field snapshot after transition |
| `source` | `VARCHAR(20)` | `NOT NULL` | Provenance (`generated`, `player`, `system`) |
| `occurred_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC event timestamp |

- **Primary Key**: `pk_story_state_changes (id)`
- **Foreign Keys**: `fk_story_state_changes_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_story_state_changes_story_sequence (story_id, sequence)`
- **Check Constraints**:
  - `ck_story_state_changes_sequence`: `sequence >= 1`
  - `ck_story_state_changes_source`: `source IN ('generated', 'player', 'system')`
- **Indexes**:
  - `ix_story_state_changes_story_id (story_id)`
  - `ix_story_state_changes_story_entity (story_id, entity_type, entity_key)`

---

### 8. `idempotency_records` (`app/models/idempotency.py`, revision `20261122_0003`)

Durable request-claim and response-replay records protecting `POST /api/stories` retries from duplicate LLM spend and duplicate archives.

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_idempotency_records`), autoincrement |
| `scope` | `VARCHAR(64)` | `NOT NULL` | Endpoint namespace (e.g. `stories.create`) |
| `key` | `VARCHAR(120)` | `NOT NULL` | Client-supplied `Idempotency-Key` header |
| `fingerprint` | `VARCHAR(64)` | `NOT NULL` | Canonical request body SHA-256 hex digest |
| `state` | `VARCHAR(20)` | `NOT NULL` | Claim lifecycle (`pending` or `completed`) |
| `status_code` | `SMALLINT` | `NULL` | Cached HTTP status code once `completed` |
| `response_body` | `JSON` | `NULL` | Cached JSON response envelope once `completed` |
| `created_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC claim creation timestamp |
| `updated_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC ownership token & 10-minute stale-pending clock |

- **Primary Key**: `pk_idempotency_records (id)`
- **Foreign Keys**: None (independent cross-request coordination table)
- **Unique Constraints**: `uq_idempotency_records_scope_key (scope, key)`
- **Check Constraints**: `ck_idempotency_records_state`: `state IN ('pending', 'completed')`

---

### 9. `narrations` (`app/models/narration.py`, revision `20261123_0004`)

Append-only turn-anchor prose narration cache (`sequence` stores the turn's `choice_selected` anchor in `story_state_changes`).

| Column | Type | Nullable | Notes |
|---|---|---|---|
| `id` | `INTEGER` | `NOT NULL` | Primary key (`pk_narrations`), autoincrement |
| `story_id` | `INTEGER` | `NOT NULL` | FK -> `stories.id` (`ON DELETE CASCADE`) |
| `sequence` | `INTEGER` | `NOT NULL` | Turn anchor (`story_state_changes.sequence` of `choice_selected`) |
| `text` | `TEXT` | `NOT NULL` | Validated 120–400 Hanzi second-person prose narration |
| `model` | `VARCHAR(80)` | `NOT NULL` | Provider model identifier that produced `text` |
| `prompt_tokens` | `INTEGER` | `NULL` | Provider prompt token usage (if reported) |
| `completion_tokens` | `INTEGER` | `NULL` | Provider completion token usage (if reported) |
| `created_at` | `DATETIME` (timezone=True) | `NOT NULL` | UTC generation timestamp |

- **Primary Key**: `pk_narrations (id)`
- **Foreign Keys**: `fk_narrations_story_id_stories (story_id -> stories.id, ON DELETE CASCADE)`
- **Unique Constraints**: `uq_narrations_story_sequence (story_id, sequence)`
- **Indexes**: `ix_narrations_story_id (story_id)`
