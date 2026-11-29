# ChainNCheck

AI-assisted review and validation of Detailed Project Reports (DPRs) for National Highway projects.
Every finding is pinned to a chainage, a page, and a code clause. Start with [PROJECT.md](PROJECT.md).

## Demo video

[![ChainNCheck demo video: click to play (22 s)](docs/media/chainncheck-demo-poster.jpg)](docs/media/chainncheck-demo.mp4)

▶ [Watch the 22-second demo](docs/media/chainncheck-demo.mp4): spot a 5.0 m underpass clearance on page 12 of a test
DPR, see ChainNCheck flag it with the page highlighted, walk the corridor km by km, and catch a length mismatch between
the report and the BOQ. Shown on the synthetic golden DPR.

## Architecture

![ChainNCheck architecture: web app, FastAPI, job runner, the seven-stage review pipeline, rules and knowledge base, optional LLM adapter, database, file storage and eval harness](docs/architecture.svg)

The web app talks to FastAPI through its `/api` proxy. Uploads go to file storage, and processing runs either inside the
API or on a Celery worker. The review pipeline in `core/` reads every page (with OCR for scans), extracts facts that keep
their page and position, builds one project model indexed by chainage, and runs 46 deterministic checks defined in
`rules/` with thresholds from `kb/`. An optional LLM helps read documents, but its output is kept only when it quotes
the page, and it never decides compliance. Every finding is stored with its evidence, and the reviewer makes the call.
More detail: [ARCHITECTURE.md](ARCHITECTURE.md).

## Quick start (no Docker)

```bash
cd backend
uv sync --python 3.12
uv run alembic upgrade head              # SQLite by default
uv run uvicorn app.main:app --reload     # http://localhost:8000/docs
```
```bash
cd frontend
pnpm install && pnpm dev                 # http://localhost:3000 — sign up (first user = admin), create a project, upload, review
```

## Full stack

```bash
cp .env.example .env    # add ANTHROPIC_API_KEY
docker compose up --build   # web :3000 · api :8000 · postgres+pgvector · redis · worker
```

## Evaluation (seeded-defect golden DPR)

```bash
cd backend
uv run python ../eval/golden/build.py --scanned   # ~135-page synthetic DPR, 20 planted defects
uv run python ../eval/run.py                      # recall / precision / clean false alarms
```

The golden DPR is **fictional** (Devgarh - Kanakpur section of "NH-1099") and every page is stamped
*SYNTHETIC TEST DPR - NOT A REAL PROJECT*. Planted defects are listed in
[eval/golden/defects.yaml](eval/golden/defects.yaml).

## Demo

```bash
cd backend
uv run python -m app.seed_demo --decisions   # demo users + processed golden project; password in data/demo-credentials.txt
```

Walkthrough script, likely questions and fallbacks: [DEMO.md](DEMO.md). Backup video: `cd frontend && pnpm demo:record`.
Thresholds awaiting engineer sign-off: [THRESHOLDS.md](THRESHOLDS.md).

## Layout

```
backend/   FastAPI app (app/), pure domain logic (core/), Celery workers, Alembic migrations, tests
frontend/  Next.js 16 reviewer UI
eval/      golden DPR generator + scorer (independent of backend/core)
rules/     check definitions (YAML)          kb/  code parameter tables, synthetic SOR
prompts/   versioned LLM prompts
docs/      architecture diagram, demo video and poster
```

Docs: [PRD](PRD.md) · [Scope](SCOPE.md) · [Features & checks](FEATURES.md) · [Architecture](ARCHITECTURE.md) ·
[Database](DATABASE.md) · [Roadmap](ROADMAP.md) · [Tasks](TASKS.md) · [Testing](TESTING_STRATEGY.md) ·
[Definition of Done](DEFINITION_OF_DONE.md) · [Agents](AGENTS.md)
