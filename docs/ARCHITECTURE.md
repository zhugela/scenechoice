# SceneChoice Architecture

## Runtime entry

`app.main:app` creates the FastAPI application.
`app.main:create_app()` registers middleware, exception handlers and routers.

## HTTP entrypoints

- `/health` process health response
- `/ui` legacy FastAPI-hosted fallback page
- `/app` and `/app/` built Vue frontend
- `/api/story-plans/preview` validate a blueprint without saving
- `/api/stories` create and list story archives
- `/api/stories/{id}` restore blueprint and state
- `/api/stories/{id}/play` apply one deterministic choice
- `/api/stories/{id}/narrations/{sequence}` generate or replay cached prose

## Main data flows

1. Inspiration → story planning prompt → DeepSeek client
2. Model JSON → Pydantic schemas → BlueprintValidator
3. Valid blueprint → StoryPlanner → story_store → SQLite
4. Player choice → play_engine → StoryStateChange timeline
5. State snapshot → narrator → cached narration record

## Module boundaries

- `app/clients/` is the only outbound HTTP layer.
- `app/schemas/` contains transport and shape contracts.
- `app/services/` contains validation, persistence, play and narration logic.
- `app/models/` contains SQLAlchemy entities.
- `app/api/` maps HTTP requests to services.
- `alembic/` owns database schema migrations.

## Frontend flow

`frontend/src/` is compiled by Vite into `frontend/dist/`.
FastAPI serves that bundle at `/app`.
The legacy page remains in `app/static/index.html` and is served at `/ui`.

## Verification and evaluation

`./check.sh` runs drift checks, Python tests, compilation and frontend build.
`evals/story_planning_cases.json` contains the fixed story-planning cases.
