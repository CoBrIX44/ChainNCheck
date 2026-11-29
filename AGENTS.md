# AGENTS.md — ChainNCheck

Instructions for AI coding agents (Claude Code, Codex, Cursor…) working in this repo, followed by
the roster of **runtime AI agents** inside the product.

---

## Part A — Coding agent guide

### Read first
[PROJECT.md](PROJECT.md) → [ARCHITECTURE.md](ARCHITECTURE.md) → [FEATURES.md](FEATURES.md) §3 →
[TASKS.md](TASKS.md). Pick tasks from TASKS.md; mark them `[x]` only when
[DEFINITION_OF_DONE.md](DEFINITION_OF_DONE.md) is met.

### Commands
```bash
docker compose up -d db redis                # infra (optional: without it the API uses SQLite)
cd backend && uv sync --python 3.12          # deps
uv run alembic upgrade head                  # migrations (DATABASE_URL, default sqlite:///./chainncheck.db)
uv run uvicorn app.main:app --reload         # API on :8000
uv run celery -A workers.celery_app worker -l info   # needs Redis
uv run pytest                                # unit + integration + eval-harness tests
uv run python ../eval/golden/build.py        # generate golden DPRs (add --scanned for OCR variant)
uv run python ../eval/extract_eval.py [--variant clean_scanned]   # extraction accuracy vs truth (M1)
uv run python ../eval/run.py                 # seeded-defect eval → recall/precision + eval/reports/*.md
uv run python ../eval/perf.py [--digital]   # 500-page timing (target < 10 min); PARSE_WORKERS sets OCR processes
uv run python -m app.seed_demo --decisions   # demo users + processed golden project (password → data/demo-credentials.txt)
uv run ruff check . ../eval && uv run ruff format --check . ../eval && uv run mypy
cd frontend && pnpm i && pnpm dev            # web on :3000, proxies /api/* → :8000
pnpm typecheck && pnpm lint && pnpm build
pnpm gen:api                                 # regenerate API types after backend schema changes
pnpm e2e                                     # Playwright UF-1 + overview + ask (starts its own API :8001 + web :3001)
pnpm demo:record                             # backup demo video → frontend/demo-video/ (see DEMO.md)
```

- The eval harness (`eval/`) must **never import `backend/core`** — it is the independent ground truth.
- New schema change: edit `app/models.py` → `uv run alembic revision --autogenerate -m "..."` → review the file.
- Pipeline entry points: `core.pipeline.extract_package(path)` (Phase 1, facts + model) and `core.pipeline.review_package(path) -> list[dict]` (Phase 2, findings; format in `eval/score.py`).
- Fact key conventions are documented in `core/extract/facts.py`; `eval/extract_eval.py` is the contract test for them.
- Set `PIPELINE_MODE=celery` to run processing on the worker; default `inline` runs it in the API process.
- `frontend/` is **Next.js 16** — read `frontend/AGENTS.md` and `node_modules/next/dist/docs/` before writing frontend code.

### Non-negotiable rules
1. **No finding without evidence.** Any new check must attach ≥ 1 `finding_evidence`.
2. **LLMs never decide numeric compliance.** Use them for extraction or narrative checks only.
3. **Never silently pass** on missing inputs — emit `unable_to_evaluate`.
4. **Thresholds live in `rules/*.yaml` or `kb/`**, never hard-coded in Python.
5. Fact keys carry their unit (`_km`, `_m`, `_cr`, `_rs`, `_pct`); chainage as numeric km. Add `pint` only when a check needs conversion.
6. Prompts live in `prompts/` with a version string; changing one requires re-running `eval`.
7. Don't commit secrets, real confidential DPRs, or full IRC code text.
8. Keep `core/` free of FastAPI/Celery imports (pure, testable).

### Adding a new check (recipe)
1. Add the entry to the right `rules/<category>.yaml` (id, title, category, severity, check, message, comment, reference, `verify`). Template variables come from the check's `fail(..., **vars)`; `{ref}` is the rule reference.
2. Implement `@check("<fn_name>")` in `backend/core/checks/<category>.py`: yield `fail(evidence, key=..., **vars)` per violation and `unable("what is missing")` when inputs are absent. Thresholds via `param(ctx, ...)` from `kb/`.
3. Unit tests in `tests/test_checks.py`: pass, fail, missing-input and boundary cases.
4. Add a planted defect for it in `eval/golden/defects.yaml` and confirm `eval` detects it.
5. Update the catalogue row in FEATURES.md.

### Adding an extractor
Schema in `core/extract/schemas.py` (Pydantic) → extractor in `core/extract/<section>.py` →
fixture pages in `tests/fixtures/` → test asserting values + provenance.

### Style
Python: ruff + mypy strict in `core/`, small pure functions, type hints everywhere.
TS: strict mode, server components by default, generated API types only (no hand-written DTOs).
Commits: conventional (`feat(checks): add GEOM-04 gradient limit`).

---

## Part B — Runtime AI agents (inside the product)

Agents are narrow, schema-bound workers orchestrated by the pipeline — not free-roaming.

| Agent | Model | Input | Output | Guardrails |
|---|---|---|---|---|
| **Section Classifier** | haiku | page text (first 1.5k chars) + ToC hints | `{section, confidence}` | Fixed taxonomy enum |
| **Fact Extractor** (one per section type) | sonnet | section pages + JSON schema | `Fact[]` with page & quote | Quote must be on page (verifier) |
| **Table Interpreter** | sonnet | table cells where parser failed to map headers | header→field mapping | Mapping applied by code, not LLM |
| **Fact Verifier** | deterministic (+haiku for fuzzy unit text) | fact + page words | confidence adjust | — |
| **Narrative Checker** | opus | retrieved chunks for NARR-xx rule | `{violated, explanation, citations[]}` | Citations validated; no citation → discarded |
| **Comment Writer** | sonnet | finding + template | formal reviewer comment | Must keep numbers & refs verbatim |
| **DPR Q&A** (P1) | opus | question + retrieved chunks + KB | answer + citations | Refuses without sources |
| **Drawing Reader** (P2) | sonnet vision | rendered drawing page | dimensions / title-block facts | Facts flagged `source=vision`, lower prior |

All agents go through `core/llm/adapter.py` (provider switch, caching, retries, tracing).
