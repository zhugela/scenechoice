# Tech Debt Tracker

> Known gaps, deferred work, and structural debt. Keep this current so debt is visible, not rediscovered each session.

## Open

| # | Area | Debt | Impact | Trigger to pay |
|---|---|---|---|---|
| 1 | Validator rule 10 | No structured `items` registry; key-item dependencies rely on prompt + human review | Rule 10 only partly enforced | Pay if real evals fail on it often; do not silently expand the schema |
| 4 | Eval evidence | 20/20 report is local/ignored and predates the venv repair | Evidence not re-run post-repair | Re-run before declaring gate passed |

## Closed

- Root-dir leftover install junk (pip-*/pytest temp) — cleaned 2026-11-12.
- **#2 Reachability** — closed 2026-12-29: [`app/services/path_simulator.py`](../../app/services/path_simulator.py) and [`POST /api/story-plans/check`](../../app/api/story_plans.py) now enumerate every deterministic choice path, report unreachable endings and dead ends, and combine that result with the existing static validator. The M1 `BlueprintValidator` behavior was left unchanged for backward compatibility.
- **#3 Fixtures** — closed 2026-12-29: added [`tests/test_blueprint_fixtures.py`](../../tests/test_blueprint_fixtures.py) (49 tests) covering 5-episode 4-character 4-ending dual-metric paths (with display order vs `priority` divergence and 0/100 clamping), exact `eq`/`gt` boundary endings, minimum (1-char) and maximum (`max_length` multi-byte Chinese) text fixtures with `StoryBlueprint` / `BlueprintValidator` / `save_blueprint` / `load_blueprint` / `play_engine.advance_story` / `load_story_state` round-trips, plus parametrized `max_length + 1` and empty-string rejection checks. Verified green (`330 passed, 2 warnings`).
- **#5 Init network** — closed 2026-12-29: upgraded [`docs/harness/init.sh`](../harness/init.sh) to support `--skip-install` and `SKIP_INSTALL=1` (skipping `pip`/`uv` install cleanly when offline or sandbox-blocked, with `-h/--help`, unknown-arg exit 2, git main-worktree `.venv` fallback, and pure LF line endings). Verified via `bash -n docs/harness/init.sh` (exit 0) and live runs with `--skip-install` and `SKIP_INSTALL=1`.
