# SceneChoice · Interactive Drama Planner

SceneChoice turns one line of inspiration into a validated interactive drama.
The model proposes a blueprint; Python validates it and the deterministic play
engine owns every state change. Prose narration is generated only after a
player action and is cached by turn.

## Current status

| Stage | State |
|---|---|
| M0 engineering foundation | complete |
| M1 planning PoC and 20-case structural evaluation | code complete; owner learning gate remains |
| M2 persistence and play API | implemented and tested |
| M3 narration and fallback UI | implemented; read gates remain |
| M4 Vue mobile frontend and `/app` mount | implemented; M4 read gate remains |
| M4-3 release preparation | local verifier, Docker image, and CI contracts |

The repository keeps implementation status separate from the owner's learning
status. A feature is not considered mastered until the corresponding read gate
in `docs/learning/` is completed.

## HTTP entrypoints

- `/app` and `/app/`: the built Vue 3 + TypeScript + Vite mobile portrait UI.
- `/ui`: the dependency-free FastAPI hosted fallback UI.
- `/health`: process health check.
- `POST /api/story-plans/preview`: validate a generated blueprint without saving it.
- `POST /api/stories` and `GET /api/stories`: create and list archives.
- `GET /api/stories/{id}` and `GET /api/stories/{id}/state`: restore blueprint and play state.
- `POST /api/stories/{id}/play`: apply one deterministic choice.
- `POST /api/stories/{id}/narrations/{seq}`: generate or replay the cached turn narration.

`/ui` remains available when `frontend/dist` has not been built. In that case
`/app` returns a controlled `503` and never exposes a server filesystem path.

## Local development

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt  # Windows
python -m pytest -q
```

Build the mobile frontend from `frontend/`:

```bash
npm install --no-audit --no-fund
npm run typecheck
npm run build
```

Start the API from the repository root:

```bash
python -m uvicorn app.main:app --reload
```

Run the no-cost release smoke after building the frontend:

```bash
python scripts/verify_m4_e2e.py
python scripts/verify_m4_e2e.py --skip-browser
```

The verifier creates and deletes a temporary SQLite fixture, clears both
DeepSeek key variables, checks `/app` assets, traversal rejection, `/ui`,
`/health`, a ready archive, and a completed archive with cached ending data.
When Python Playwright and Chromium are available it also drives the real page
at 390×844 and verifies the ready-story play flow plus completed-story reload.

## Container image

The multi-stage Dockerfile builds the Vue bundle with Node 22, copies only the
production bundle into Python 3.12, runs as the unprivileged `scenechoice` user,
applies Alembic migrations, and starts Uvicorn on port 8000.

```bash
docker build -t scenechoice:local .
docker run --rm -p 8000:8000 \
  -e SCENECHOICE_DATABASE_URL=sqlite:////app/scenechoice.db \
  scenechoice:local
```

Do not place API keys in the image or command history. Supply
`SCENECHOICE_DEEPSEEK_API_KEY` through the runtime secret mechanism when model
calls are intentionally enabled.
