# Plans

> This file is the routing index for planning artifacts. Active work lives in `docs/exec-plans/active/`; finished work in `docs/exec-plans/completed/`.

## Roadmap

| Stage | Content | State |
|---|---|---|
| M0 | FastAPI skeleton, config, unified response/exception, request ID, pytest suite | done |
| M1 | Story-planning PoC — schema, validator, retry loop, preview API, eval set | **done** · 20/20 structure eval · **stage gate passed (2026-12-29)** (`sc-m1-01`..`sc-m1-04` passing) |
| M2 | Domain model, SQL, persistence, play engine, idempotency, version contract | **code complete** · 读门口述未过（`sc-m2-07/08/09/13/14` blocked） |
| M3 | Player loop HTTP + prose narration (POST + `no-store`) + `/state` carries latest narration & reached ending + minimal frontend (`/ui`) | **code complete** · 读门口述未过（`sc-m3-01/02/03/04/05` blocked） |

## Current gate

- **M1 stage gate: passed on 2026-12-29** (see `docs/quality/2026-11-06-scenechoice-m1-acceptance-audit.md`):
  1. Structure, business rules, error handling, observability implemented and proven (`sc-m1-01` passing).
  2. Fixed 20-case real-model eval ≥ 16/20 — achieved 20/20 (`sc-m1-02` passing).
  3. Owner completed all 6 checklist items in `docs/learning/scenechoice-m1-learning-review.md` and all 6 spoken defense questions in `docs/learning/m1-gate-self-test.md` (`sc-m1-03` & `sc-m1-04` passing).
  4. M1 scope boundary preserved prior to gate sign-off.
- **Blocking now:** M2 / M3 owner read-gates. All 10 user-visible M2/M3 slices (`sc-m2-07/08/09/13/14` and `sc-m3-01/02/03/04/05`) are implemented and mutation-verified, and remain `blocked` in `docs/harness/feature_list.json` until the owner completes spoken defense per `docs/learning/read-gate-m2.md` and `docs/learning/read-gate-m3.md`.

## Active plans

- `docs/exec-plans/active/` — see index there.

## Historical (design/implementation) plans

- `docs/plans/2026-10-26-scenechoice-design.md`
- `docs/plans/2026-10-26-scenechoice-m0-implementation.md`
- `docs/plans/2026-11-05-scenechoice-m1-story-planning-design.md` (M1 baseline)
- `docs/plans/2026-11-06-scenechoice-competitor-capability-adoption.md`
- `docs/plans/2026-11-06-scenechoice-m1-implementation.md`
- `docs/plans/2026-11-07-scenechoice-m1-test-improvement-plan.md`

## Process

- One active feature at a time; status lives in `docs/harness/feature_list.json`.
- A plan moves from `active/` to `completed/` only when its feature is `passing` with evidence.
- Known gaps and deferred work are tracked in `docs/exec-plans/tech-debt-tracker.md`, not in chat.
