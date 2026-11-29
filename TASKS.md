# Tasks — ChainNCheck

Status: `[ ]` todo · `[~]` in progress · `[x]` done (only when [DEFINITION_OF_DONE.md](DEFINITION_OF_DONE.md) is met).
Size: S ≤ 2 h · M ≤ 4 h · L ≤ 1 day. Owner tags: `BE` backend · `AI` extraction/LLM · `FE` frontend · `DOM` domain.

## Phase 0 — Foundation
- [x] T-001 `BE` S — Scaffold repo layout per ARCHITECTURE §10; uv project; Next.js app
- [x] T-002 `BE` S — docker-compose: db (pgvector), redis, api, worker, web
- [x] T-003 `BE` M — SQLAlchemy models + Alembic migration for DATABASE.md tables
- [x] T-004 `BE` S — Auth (email/password, JWT cookie, roles) + project membership guard
- [x] T-005 `BE` S — CI: ruff, mypy, pytest, eslint, build
- [x] T-006 `DOM` L — Build golden DPR v0 (synthetic ~135 pp PDF + BOQ.xlsx) from templates — `eval/golden/` (clean / defected / scanned variants)
- [x] T-007 `DOM` M — `eval/golden/defects.yaml`: 20 planted defects mapped to rule IDs + locations
- [x] T-008 `BE` M — Eval harness `eval/run.py`: match findings to planted defects → recall/precision report

## Phase 1 — Ingestion & extraction
- [x] T-101 `BE` M — Upload API, file hashing (sha256 dedupe per project), storage, document records — *resumable chunked upload deferred*
- [x] T-102 `BE` M — PDF parse with PyMuPDF: page text + word bboxes; page images
- [x] T-103 `AI` M — OCR fallback (RapidOCR = PaddleOCR models on ONNX, offline) with text-density detector
- [x] T-104 `AI` M — Table extraction: PyMuPDF `find_tables` (digital) + OCR table rebuild (whitespace rivers + ruling lines) — *Docling deferred, not needed on current data*
- [x] T-105 `AI` M — Section classifier (ToC heuristics + haiku fallback) + taxonomy enum
- [x] T-106 `AI` M — LLM adapter: provider switch, forced-tool JSON schema, disk cache, retries — *not yet exercised against the live API (no key)*
- [x] T-107 `AI` M — Extractor: project metadata (name, NH no., length, chainages, lane config, terrain, design speed)
- [x] T-108 `AI` L — Extractor: structures list (table parser + LLM header mapping)
- [x] T-109 `BE` M — Extractor: BOQ from xlsx (bills, items, qty, rate, amount)
- [x] T-110 `AI` M — Extractor: BOQ/abstract tables from PDF
- [x] T-111 `AI` M — Extractor: traffic (AADT, PCU, growth, VDF, LDF) & pavement design (msa, CBR, layers, code ref)
- [x] T-112 `AI` M — Extractor: segments/TCS, curves, gradients (from design chapter tables)
- [x] T-113 `AI` S — Extractor: clearances & LA status
- [x] T-114 `BE` M — Fact verifier (quote-on-page, value-in-quote, plausibility ranges) — *unit conversion not needed yet; add pint when a check needs it*
- [x] T-115 `BE` M — Project Model builder: canonical values, typed tables, chainage interval index
- [~] T-116 `BE` S — Chunk + embed (bge-m3) into pgvector — *chunks stored; Ask uses BM25 over page passages instead of embeddings (no 2 GB model needed). Add bge-m3 if recall on real DPRs requires it*
- [x] T-117 `BE` S — SSE pipeline progress events

## Phase 2 — Check engine
- [x] T-201 `BE` M — Rule YAML schema + loader + registry + runner + `unable_to_evaluate`
- [x] T-202 `BE` M — Findings composer: message/comment templates, dedupe_key, evidence attach, stale handling
- [x] T-203 `DOM` M — KB tables: design speeds, widths, gradients, e/f, clearances, code editions, checklist, cost norms (`kb/*.yaml`, all marked `verify`)
- [x] T-204 `BE` M — COMP-01..06, 08 presence checks — *COMP-07 (sensitivity analysis present) not implemented*
- [x] T-205 `BE` L — CONS-01..10 consistency checks
- [x] T-206 `BE` M — GEOM-01..08 — *GEOM-09 (junction spacing) not implemented*
- [x] T-207 `BE` M — PAVE-01..05 (incl. msa recompute)
- [x] T-208 `BE` M — COST-01..05, 07 — *COST-06 (earthwork vs profile) not implemented; PAVE-05 covers pavement quantities*
- [x] T-209 `DOM` M — Cost/km bands + SOR rates — *synthetic placeholders, must be replaced with real benchmark data*
- [x] T-210 `BE` S — ECON-01..03, ENV-01..03 — *ECON-04 not implemented; ENV-01 checks clearance status, not GIS forest crossing*
- [x] T-211 `AI` M — NARR-02 deterministic; NARR-01/03/04 LLM checks with verified citations — *not yet run against a live LLM*
- [x] T-212 `AI` S — Suggested comments from per-rule templates — *LLM comment-writer agent not needed so far*
- [x] T-213 `BE` S — Re-run checks on fact edit; reviewer decisions kept, stale findings retained

## Phase 3 — Reviewer UI
- [x] T-301 `FE` S — Design tokens + base components (buttons, severity badges with icon + label, status pills, fields, toast with undo) — hand-built on Tailwind v4, shadcn not needed
- [x] T-302 `FE` S — Typed API client: `openapi-typescript` types + `openapi-fetch`, TanStack Query (`pnpm gen:api` regenerates)
- [x] T-303 `FE` M — Projects list + create project + upload with progress
- [x] T-304 `FE` S — Pipeline progress: SSE with polled-status fallback (shares one query cache)
- [x] T-305 `FE` L — Findings dashboard: filters, grouping, keyboard nav
- [x] T-306 `FE` L — Evidence viewer: server-rendered page images + bbox overlays (auto-scroll, zoom), workbook cell in sheet context, computed-vs-reported table
- [x] T-307 `FE` M — Reviewer actions + comment editor + undo
- [x] T-308 `FE` M — Fact review panel
- [x] T-309 `BE` M — Comment matrix export XLSX + PDF (PyMuPDF Story; no WeasyPrint needed)
- [x] T-310 `FE` S — Manual observation from page selection

## Phase 4 — Differentiators
- [x] T-401 `FE` L — Chainage strip (SVG): sections (terrain, design speed, bypass hatched), structures by type, curves, gradient profile, clearance stretches, finding pins by severity; zoom; pin → finding
- [x] T-402 `FE` S — Completeness scorecard (chapters, annexures, drawings, GAD coverage, clearances) + approver tiles with indicative readiness
- [x] T-403 `FE` S — Cost benchmark tile (civil cost/km vs KB band; flagged as synthetic until real benchmark data)
- [x] T-404 `AI` M — Ask-the-DPR: BM25 over page passages + fact matching, works without an LLM; LLM answers kept only with verbatim citations
- [x] T-405 `FE` M — Rule admin: DB overrides (enabled / severity / rule params, validated), dry run vs current findings, reset; admin-only, audited

## Phase 5 — Hardening & demo
- [x] T-501 `BE` M — Perf: parallel per-document workers, 500 pp < 10 min — *parallel page-range OCR (`PARSE_WORKERS`), 3.6 min / 500 scanned pp, 0.7 min digital; `eval/perf.py`*
- [x] T-502 `FE` S — Error/empty states pass — *app `error.tsx` / `not-found.tsx`, project 404 vs error, failed-processing banner*
- [x] T-503 `BE` S — Seed demo project script — *`python -m app.seed_demo [--scanned] [--decisions]`*
- [x] T-504 `ALL` M — Playwright e2e for UF-1 — *`frontend/e2e/uf1-review.spec.ts`, runs in CI*
- [x] T-505 `ALL` M — Pitch deck + demo script + backup recording — *`DEMO.md`, `pnpm demo:record`, deck as a Claude artifact*
- [ ] T-506 `DOM` S — Final sign-off of `verify: true` thresholds used in demo — *sheet ready in `THRESHOLDS.md`; needs a domain engineer*
