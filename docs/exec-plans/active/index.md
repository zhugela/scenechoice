# Active Exec Plans

> One active plan per in-progress feature. When a feature reaches `passing` (with evidence in `docs/harness/feature_list.json`), move its plan to `../completed/`.
> User-visible M2/M3 slices remain `blocked` here until the owner completes the corresponding read-gate defense (`docs/harness/agent-loop-playbook.md` R7 / R14).

## Currently active / blocked on owner read-gate

- `in_progress`: None.
- `not_started` (highest priority): `sc-m1-03` owner personal mastery verification (`docs/learning/scenechoice-m1-learning-review.md` — personal defense checklist, not a code-build plan).

| Feature ID | Status | Plan | Blocker |
|---|---|---|---|
| `sc-m2-07` | `blocked` | [PLAN-m2-batch7-play-http-endpoint.md](PLAN-m2-batch7-play-http-endpoint.md) | Waiting on owner M2 batch 7 read-gate (`docs/learning/read-gate-m2.md`) |
| `sc-m2-08` | `blocked` | [PLAN-m2-batch8-blueprint-version.md](PLAN-m2-batch8-blueprint-version.md) | Waiting on owner M2 batch 8 read-gate (`docs/learning/read-gate-m2.md`) |
| `sc-m2-09` | `blocked` | [PLAN-m2-batch9-play-parity.md](PLAN-m2-batch9-play-parity.md) | Waiting on owner M2 batch 9 read-gate (`docs/learning/read-gate-m2.md`) |
| `sc-m2-13` | `blocked` | [PLAN-m2-batch13-timestamps.md](PLAN-m2-batch13-timestamps.md) | Waiting on owner M2 batch 13 read-gate (`docs/learning/read-gate-m2.md`) |
| `sc-m2-14` | `blocked` | [PLAN-m2-batch14-idempotency.md](PLAN-m2-batch14-idempotency.md) | Waiting on owner M2 batch 14 read-gate (`docs/learning/read-gate-m2.md`) |
| `sc-m3-01` | `blocked` | [PLAN-m3-batch1-narration.md](PLAN-m3-batch1-narration.md) | Waiting on owner M3 batch 1 read-gate (`docs/learning/read-gate-m3.md`) |
| `sc-m3-01` (P0 anchor fix) | `blocked` | [PLAN-m3-batch1-fix-anchor.md](PLAN-m3-batch1-fix-anchor.md) | Companion P0 turn-anchor cache fix for `sc-m3-01`; waiting on `docs/learning/read-gate-m3.md` |

## Template for a new active plan

Create `YYYY-MM-DD-<feature-id>.md` with:

- Goal (one sentence) and which `feature_list.json` id it satisfies.
- Scope: files/layers touched; explicit non-goals.
- Steps (small, verifiable).
- Verification: exact commands and the pass condition.
- Risks / rollback.
