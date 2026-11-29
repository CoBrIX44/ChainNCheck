# Architecture — ChainNCheck

## 1. Principles

1. **LLM reads, rules judge, human decides.** Numeric/code compliance is deterministic Python;
   LLMs extract facts and handle fuzzy narrative checks only.
2. **Provenance everywhere.** A fact without (document, page, bbox|cell) cannot be used by a rule.
3. **Never silently pass.** If a rule's inputs are missing, it emits an *unable-to-evaluate* Info finding.
4. **Idempotent & cached pipeline.** Each stage keyed by content hash + version; re-runs are cheap
   and deterministic.
5. **Pluggable providers.** LLM, OCR, and storage behind interfaces for on-prem deployment.

## 2. System context

```mermaid
flowchart TB
  U[Reviewer / Approver / Consultant] -->|HTTPS| WEB[Next.js web app]
  WEB -->|REST + SSE| API[FastAPI]
  API --> DB[(PostgreSQL + pgvector)]
  API --> FS[(File storage)]
  API -->|enqueue| Q[(Redis)]
  Q --> W[Celery workers]
  W --> DB
  W --> FS
  W --> LLM[LLM provider adapter<br/>Claude / on-prem]
  W --> OCR[OCR / layout<br/>PaddleOCR · Docling]
  KB[(Code KB<br/>IRC/MoRTH clauses, tables, editions)] --> W
  RULES[(rules/*.yaml)] --> W
```

## 3. Processing pipeline

```mermaid
flowchart LR
  S1[1 Ingest<br/>hash, store, split pages] --> S2[2 Parse<br/>text+layout, tables]
  S2 --> S3[3 OCR<br/>scanned pages only]
  S3 --> S4[4 Classify<br/>page → DPR section]
  S4 --> S5[5 Chunk & embed]
  S4 --> S6[6 Extract facts<br/>schema-constrained LLM + table parsers]
  S6 --> S7[7 Verify facts<br/>value present on page? units? range?]
  S7 --> S8[8 Build Project Model<br/>reconcile, chainage index]
  S8 --> S9[9 Run checks<br/>deterministic + LLM]
  S5 --> S9
  S9 --> S10[10 Findings + evidence<br/>dedupe, severity, comment text]
```

| Stage | Detail |
|---|---|
| 1 Ingest | SHA-256 per file; PDF split into pages; XLSX sheets registered |
| 2 Parse | PyMuPDF text with word coordinates and `find_tables` for ruled tables; text-density test decides if OCR is needed (Docling optional, not used yet) |
| 3 OCR | RapidOCR (PaddleOCR models, ONNX, CPU) on the page image at 150 dpi, split into page ranges across a process pool when a document has ≥ 8 scanned pages (`PARSE_WORKERS`, default cpu/4 capped at 4, ONNX threads capped per worker); tables rebuilt from text lines using whitespace rivers + detected ruling lines; OCR look-alike repair for acronyms and ID columns |
| 4 Classify | (a) Detect ToC & chapter headings → section ranges; (b) Haiku classifies remaining pages into a fixed taxonomy |
| 5 Chunk & embed | Section-aware chunks (~800 tokens) with page refs → pgvector (for Q&A + narrative checks) |
| 6 Extract | Per section, run the relevant **extractor**: deterministic table parsers (BOQ, structure lists, traffic tables) first, LLM extraction with JSON schema for prose/irregular tables. Output = `Fact{key, value, unit, page, bbox, source_text, confidence, extractor}` |
| 7 Verify | Source text must contain the value (normalized); unit conversion via pint; range sanity; LLM facts not found verbatim get confidence × 0.5 |
| 8 Model | Multiple facts for the same key (e.g. project length from 4 places) are **all kept** — consistency checks need the disagreement. A *canonical* value is chosen by source priority + confidence. Segments indexed by chainage interval tree |
| 9 Checks | Rule engine loads YAML, resolves inputs from model, runs Python check fn; LLM checks run on retrieved chunks with required citations |
| 10 Findings | Dedupe by (rule, chainage range, evidence); compose suggested comment from template; store |

Stages 2–6 run **per document in parallel**; 8–10 run per project after all documents finish (or
incrementally when a fact is edited by a reviewer).

## 4. Rule engine

```yaml
# rules/geometric.yaml
- id: GEOM-04
  title: Gradient within ruling gradient for terrain
  category: geometric
  severity: major
  check: gradient_limit                 # python fn registered with @check("gradient_limit")
  reference: "IRC:73 / IRC:SP:84 - ruling gradients"
  message: "Gradient {grade}% ({range}) exceeds the ruling {limit}% for {terrain} terrain."
  comment: "Gradient of {grade}% between {range} exceeds the ruling gradient of {limit}% ... ({ref})."
  verify: true                          # thresholds come from kb/design_params.yaml (defaults to verify)
```

```python
@check("gradient_limit")
def gradient_limit(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    limits = param(ctx, "design", "gradient_pct")
    for gid in ctx.model.entity_ids("grade"):
        g = ctx.model.entity("grade", gid)
        ...
        if abs(val) > limits[terrain]["ruling"]:
            yield fail([g["gradient_pct"]], key=gid, chainage=(a, b), grade=val, limit=..., terrain=terrain)
    # no input data -> yield unable("no vertical profile data were found")  (never a silent pass)
```

The runner (`core/engine/runner.py`) renders `message`/`comment` from the result's variables, attaches
evidence (fact → doc, page, bbox / sheet cell, quote), and builds a stable `dedupe_key` so reviewer
decisions survive re-runs. `review_package(path)` (core/pipeline.py) = extract + review, used by eval.

Check types:
- **Threshold** (entity value vs. param table)
- **Recompute** (re-derive a number, e.g. msa, R_min, BOQ amount, and compare with reported)
- **Consistency** (all facts with the same key agree within tolerance)
- **Presence** (required section/annex/drawing found)
- **Benchmark** (value within statistical band from reference dataset)
- **LLM** (prompted judgment over retrieved chunks; must return cited spans; output validated)

## 5. LLM usage policy

| Rule | Why |
|---|---|
| JSON-schema tool output only; Pydantic validation; retry ≤ 2 | No free-text parsing |
| Responses cached by (input hash, prompt version, model); the cache is the determinism guarantee (current SDK exposes no temperature) | Determinism, cost |
| Every extracted value must cite page + quote; verified in stage 7 | Hallucination guard |
| LLM never decides numeric compliance | Explainability, testability |
| Send only the needed pages/chunks, never whole volumes | Cost, context quality |
| Prompts versioned in `prompts/` and covered by eval set | Regression safety |
| Provider adapter interface: `complete(schema, messages) -> model` | On-prem swap |

## 6. Code knowledge base

`kb/` holds, per code & edition: clause IDs, short paraphrased rule statements, and parameter
tables (design speeds, lane widths, gradients, e/f values, VDF defaults…) as YAML/CSV, plus an
*editions table* (current vs. superseded) used by PAVE-02 / NARR-02. Full code text is **not**
redistributed; if the team has licensed PDFs they can be indexed locally for Q&A.

## 7. API surface (summary)

```
POST   /projects                      create
POST   /projects/{id}/files           upload (multipart, chunked)
GET    /projects/{id}/status          SSE pipeline events
GET    /projects/{id}/facts?key=      facts with provenance
PATCH  /facts/{id}                    reviewer correction → re-run dependent checks
GET    /projects/{id}/findings        filters: severity, category, chainage, status
PATCH  /findings/{id}                 accept/reject/edit
POST   /projects/{id}/findings        manual finding
GET    /projects/{id}/export?fmt=xlsx comment matrix
GET    /documents/{id}/pages/{n}      page text, word boxes, tables, section
GET    /documents/{id}/pages/{n}/image  rendered page (PNG, cached)
GET    /documents/{id}/sheets/{name}  workbook rows around a cell
GET    /projects/{id}/findings/summary  counts by severity / category / status
POST   /projects/{id}/checks          re-run checks
GET    /projects/{id}/events          SSE pipeline progress
GET    /projects/{id}/overview        chainage strip, completeness, cost benchmark, readiness
POST   /projects/{id}/ask             grounded Q&A (BM25 + facts; LLM answer only with verbatim citations)
GET    /rules                         catalogue with effective vs default settings
PUT    /rules/{id}/override           admin override (enabled / severity / params), audited
DELETE /rules/{id}/override           reset to YAML defaults
POST   /rules/{id}/dry-run            proposed vs current findings on one project (nothing saved)
```

## 8. Deployment

`docker compose` services: `web`, `api`, `worker` (×N), `db`, `redis`, optional `langfuse`,
optional `ollama`. Files on a named volume. Single VM with 16 GB RAM for the demo.

## 9. Security

- Auth: email/password (argon2) + JWT httpOnly cookie; roles: admin, reviewer, approver, consultant.
- Project-level authorization on every query.
- Files encrypted at rest (volume encryption / MinIO SSE); TLS in transit.
- Audit log for uploads, fact edits, finding decisions, rule changes.
- Secrets via env; never logged. LLM logs scrub document text in production mode.

## 10. Repository layout

```
ChainNCheck/
  backend/
    app/            # FastAPI routers, auth, deps
    core/
      ingest/       # parse, ocr, classify
      extract/      # extractors per section + schemas
      model/        # project model build/reconcile, chainage index
      checks/       # check functions by category
      engine/       # rule loader, runner, findings composer
      llm/          # provider adapter, prompts loader, cache
      export/       # comment matrix xlsx/pdf
    workers/        # celery tasks
    migrations/
    tests/
  frontend/         # Next.js app
  rules/            # *.yaml check definitions
  kb/               # code parameter tables & editions
  prompts/          # versioned prompts
  eval/             # golden DPR, seeded defects, scorer
  samples/          # demo inputs (non-confidential)
  docker-compose.yml
```
