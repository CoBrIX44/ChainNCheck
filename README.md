# ChainNCheck

AI-assisted review and validation of Detailed Project Reports (DPRs) for National Highway projects.
Every finding is pinned to a chainage, a page, and a code clause. Start with [PROJECT.md](PROJECT.md).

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
```

Docs: [PRD](PRD.md) · [Scope](SCOPE.md) · [Features & checks](FEATURES.md) · [Architecture](ARCHITECTURE.md) ·
[Database](DATABASE.md) · [Roadmap](ROADMAP.md) · [Tasks](TASKS.md) · [Testing](TESTING_STRATEGY.md) ·
[Definition of Done](DEFINITION_OF_DONE.md) · [Agents](AGENTS.md)
