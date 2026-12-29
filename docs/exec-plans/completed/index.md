# Completed Exec Plans

> Plans whose feature is `passing` in `docs/harness/feature_list.json` with recorded evidence. Kept for history; not active work.

| Milestone / Feature | Plan | Evidence |
|---|---|---|
| M1 impl (`sc-m1-01`) | [2026-11-06-scenechoice-m1-implementation.md](../../plans/2026-11-06-scenechoice-m1-implementation.md) | 94 pytest passing; M1 acceptance audit section 2 |
| M1 test hardening | [2026-11-07-scenechoice-m1-test-improvement-plan.md](../../plans/2026-11-07-scenechoice-m1-test-improvement-plan.md) | Review findings addressed in code/tests |
| M2 batch 6 (`sc-m2-06`) | [PLAN-m2-batch6-error-mapping.md](PLAN-m2-batch6-error-mapping.md) | Single-source provider error mapping + `/api/stories` matrix (`158 passed`) |
| M2 batch 10 (`sc-m2-10`) | [PLAN-m2-batch10-hardening.md](PLAN-m2-batch10-hardening.md) | `save_blueprint` savepoint outer-tx fix & tests, single-source business error codes, neutral `blueprint_contract.py` (`201 passed`) |
| M2 batch 11 (`sc-m2-11`) | [PLAN-m2-batch11-commit-boundary.md](PLAN-m2-batch11-commit-boundary.md) | Explicit engine `session.commit()` boundary + `version_is_supported()` single source (`204 passed`) |
| M2 batch 12 (`sc-m2-12`) | [PLAN-m2-batch12-sqlite-settings.md](PLAN-m2-batch12-sqlite-settings.md) | SQLite `busy_timeout=5000` + file-backed `WAL` + concurrency docs (`207 passed`) |
| Infra batch 17 (`sc-infra-02`) | [PLAN-batch17-ai-review-upsert.md](PLAN-batch17-ai-review-upsert.md) | PR AI review single-comment upsert + diff truncation header (`245 passed`) |
