# Tech Stack — ChainNCheck

Chosen for: hackathon speed, strong Python document/AI ecosystem, single-machine demo, and a path
to on-prem deployment.

## Backend

| Layer | Choice | Why |
|---|---|---|
| Language | **Python 3.12** | Best PDF/OCR/ML ecosystem |
| API | **FastAPI** + Pydantic v2 | Typed schemas shared with extraction; OpenAPI for the frontend |
| Jobs | **Celery** + **Redis** (or RQ if simpler) | Long-running parse/extract/check jobs; worker runs a thread pool (`--pool threads --concurrency 2`), OCR fans out to processes |
| DB | **PostgreSQL 16** + **pgvector** | Relational project model + embeddings in one store. Models are portable (JSON/vector variants) so tests and Docker-less dev run on SQLite |
| ORM / migrations | SQLAlchemy 2 + Alembic | |
| Object storage | Local FS volume (MinIO optional) | Original files, page images |
| Progress events | Server-Sent Events | Simple live pipeline status |

## Document processing

| Need | Choice | Fallback |
|---|---|---|
| PDF text + layout | **PyMuPDF** (fitz) | pdfplumber |
| Tables (digital) | **PyMuPDF `find_tables`** | Docling (heavier; add if real DPR layouts need it) |
| OCR (scanned pages) | **RapidOCR** — PaddleOCR models on ONNX Runtime, pip-only, offline; page ranges in parallel processes (`PARSE_WORKERS`) | Tesseract 5 |
| Excel BOQ | openpyxl + pandas | |
| Page images for viewer & vision | PyMuPDF render @150 dpi | |

## AI

| Use | Model (via provider adapter) | Notes |
|---|---|---|
| Page/section classification | `claude-haiku-5-5` | cheap, fast; ToC heuristics first |
| Structured fact extraction | `claude-sonnet-5-5` with JSON-schema tool output | fallback only (deterministic extractors first); cached by (input, prompt version, model) |
| Narrative/complex reasoning checks, Q&A | `claude-opus-5-5` (fallback sonnet) | only on retrieved chunks, never whole DPR |
| Drawing reading (P2) | Claude vision on rendered pages | |
| Embeddings | `bge-m3` (local, multilingual) via sentence-transformers | keeps embeddings on-prem |
| On-prem option | Ollama / vLLM + open-weights model behind same adapter | for sovereign deployments |

Prompt caching is used for the long, fixed system prompts (schema + instructions).

## Rules engine

- Rules defined in **YAML** (`rules/*.yaml`) + Python check functions registered by ID.
- Formula evaluation with a safe expression evaluator (`simpleeval`) for simple threshold rules;
  complex checks as Python functions.
- Units: keys carry their unit (`_km`, `_m`, `_cr`, `_rs`); add **pint** when a check needs conversion.

## Frontend

| Layer | Choice |
|---|---|
| Framework | **Next.js 16** (App Router, React 19) + TypeScript; Tailwind v4 |
| UI | Tailwind CSS v4 + small hand-built components (tokens from DESIGN_SYSTEM.md), lucide icons |
| Data | TanStack Query; `openapi-fetch` client typed by `openapi-typescript` (`pnpm gen:api`) |
| PDF viewer | Server-rendered page images (`/documents/{id}/pages/{n}/image`) with bbox overlays — same path for digital and scanned PDFs |
| Tables | TanStack Table |
| Charts / chainage strip | Custom SVG + visx |
| Comment matrix export | Server-side openpyxl (XLSX) and PyMuPDF Story (PDF) |

## Tooling

| Purpose | Tool |
|---|---|
| Python deps | **uv** |
| Lint/format | ruff, mypy (strict on `core/`), eslint, prettier |
| Tests | pytest (unit, API, golden gates), Playwright (UF-1 e2e) |
| Containers | Docker + docker compose |
| CI | GitHub Actions: lint → unit → eval (golden DPR) → build |
| Observability | structlog JSON logs; Langfuse (self-hosted) for LLM traces & cost |

## Environment variables

```
DATABASE_URL=postgresql+psycopg://chain:chain@db:5432/chainncheck
REDIS_URL=redis://redis:6379/0
STORAGE_DIR=/data/files
LLM_PROVIDER=anthropic        # anthropic | ollama | vllm
ANTHROPIC_API_KEY=            # never commit
MODEL_CLASSIFY=claude-haiku-5-5
MODEL_EXTRACT=claude-sonnet-5-5
MODEL_REASON=claude-opus-5-5
EMBED_MODEL=BAAI/bge-m3
```
