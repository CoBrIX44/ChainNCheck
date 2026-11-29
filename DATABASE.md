# Database — ChainNCheck

PostgreSQL 16 + pgvector. All tables have `id uuid pk default gen_random_uuid()`,
`created_at timestamptz default now()`. Migrations via Alembic.

## 1. ER overview

```mermaid
erDiagram
  users ||--o{ project_members : ""
  projects ||--o{ project_members : ""
  projects ||--o{ documents : ""
  documents ||--o{ pages : ""
  pages ||--o{ chunks : ""
  projects ||--o{ facts : ""
  pages ||--o{ facts : "evidence"
  projects ||--o{ segments : ""
  projects ||--o{ structures : ""
  projects ||--o{ boq_items : ""
  projects ||--o{ check_runs : ""
  check_runs ||--o{ findings : ""
  rules ||--o{ findings : ""
  findings ||--o{ finding_evidence : ""
  findings ||--o{ finding_events : ""
  projects ||--o{ audit_log : ""
```

## 2. Tables

### Identity & projects
```sql
users(id, email unique, name, password_hash, role text check (role in ('admin','reviewer','approver','consultant')))
projects(id, name, nh_number, states text[], stage text,          -- feasibility | dpr | revision
         contract_mode text, status text, created_by uuid → users)
project_members(project_id → projects, user_id → users, role text, primary key(project_id,user_id))
```

### Documents
```sql
documents(id, project_id, filename, sha256, mime, kind text,      -- pdf | xlsx
          volume_label text, page_count int, status text, error text, revision int default 0)
pages(id, document_id, page_no int, section text,                 -- classified DPR section
      section_confidence real, text text, words jsonb,            -- [{t,x0,y0,x1,y1}]
      is_ocr bool, ocr_confidence real, image_path text,
      unique(document_id, page_no))
sheets(id, document_id, name, n_rows, n_cols)                     -- for xlsx
chunks(id, page_id, section text, content text, embedding vector(1024), token_count int)
create index on chunks using hnsw (embedding vector_cosine_ops);
```

### Project model
```sql
facts(id, project_id, key text,                                   -- e.g. project.length_km
      entity_type text, entity_id uuid null,                      -- optional link to segment/structure
      value_num numeric null, value_text text null, unit text null,
      chainage_from numeric null, chainage_to numeric null,       -- km
      page_id uuid null, sheet_id uuid null, cell text null,      -- provenance
      bbox real[4] null, source_text text,
      confidence real, extractor text, extractor_version text,
      is_canonical bool default false, edited_by uuid null, edited_value jsonb null)
create index on facts(project_id, key);

segments(id, project_id, from_km numeric, to_km numeric, terrain text, lane_config text,
         carriageway_w numeric, shoulder_w numeric, median_w numeric, row_w numeric,
         design_speed numeric, is_bypass bool)
curves(id, project_id, chainage numeric, radius_m numeric, superelevation numeric, design_speed numeric)
grades(id, project_id, from_km numeric, to_km numeric, gradient_pct numeric, vc_length_m numeric)
structures(id, project_id, type text, chainage numeric, span_arrangement text,
           total_length_m numeric, vertical_clearance_m numeric, proposal text)
junctions(id, project_id, chainage numeric, type text, crossing_road text)
traffic_surveys(id, project_id, location_km numeric, days int, aadt numeric, pcu numeric,
                vehicle_mix jsonb, growth_rates jsonb, vdf jsonb, ldf numeric, survey_date date)
pavement_designs(id, project_id, carriageway text, design_life_yr int, design_msa numeric,
                 cbr numeric, layers jsonb, code_ref text)
boq_items(id, project_id, bill text, item_no text, description text, unit text,
          qty numeric, rate numeric, amount numeric, sheet_id uuid, row int)
cost_abstract(id, project_id, head text, amount numeric, pct numeric)
clearances(id, project_id, type text, status text, area_ha numeric, chainage_from numeric, chainage_to numeric)
land_acquisition(id, project_id, village text, stage text, area_ha numeric, acquired_pct numeric)
```
Each typed row carries `fact_ids uuid[]` pointing back to the facts it was built from.

### Rules & findings
```sql
rules(id text pk,                                                 -- 'GEOM-04'
      version text,  -- content hash of the YAML definition category text, severity text, definition jsonb, -- parsed YAML
      enabled bool, verify bool, updated_by uuid, updated_at timestamptz,
      unique(id, version))
check_runs(id, project_id, started_at, finished_at, rules_version_hash text,
           model_versions jsonb, status text)
findings(id, project_id, check_run_id, rule_id text, rule_version text, reference text, verify bool,
         severity text, category text, title text, message text, suggested_comment text,
         chainage_from numeric, chainage_to numeric,
         computed jsonb,                                          -- {reported: x, expected: y, limit: z}
         confidence real, origin text,                            -- auto | manual | llm
         status text default 'open',                              -- open|accepted|rejected|edited|stale
         final_comment text, dedupe_key text, unique(project_id, dedupe_key))
finding_evidence(id, finding_id, fact_id null, page_id null, sheet_id null, cell text,
                 bbox real[4], quote text, role text)             -- reported | conflicting | reference
finding_events(id, finding_id, user_id, action text, reason text, before jsonb, after jsonb)
```

### Knowledge base & audit
```sql
code_docs(id, code text, edition text, title text, status text)  -- current | superseded
code_params(id, code_doc_id, table_key text, params jsonb)       -- e.g. 'ruling_gradient'
audit_log(id, project_id null, user_id, action text, target text, payload jsonb)
llm_cache(key text pk, model text, prompt_version text, response jsonb, created_at)
```

## 2b. Columns added during implementation

- `projects.progress jsonb` (pipeline stage + per-document progress, read by the SSE endpoint)
- `documents.storage_path`; `pages.width/height/tables jsonb`
- `facts.entity_key text` (e.g. `MNB-5`), `facts.section`, `facts.label`, `facts.flags jsonb`
- `findings.reference`, `findings.verify`; `rules.version` / `findings.rule_version` are content hashes

- `facts.seq` — extraction order; facts are reloaded in this order so the DB-built model (and every
  canonical-value tie-break) matches the in-memory pipeline exactly
- `rule_overrides(rule_id pk, enabled, severity, params jsonb, updated_by, updated_at)` — admin overrides
  of YAML rules; an override changes the rule's version hash

## 3. Key conventions

- Chainage stored as **numeric km** (`123.450`); formatted `km 123+450` in UI.
- Facts are append-only; edits stored in `edited_value` + `finding_events`/`audit_log`.
- `dedupe_key = rule_id + chainage range + sorted evidence ids` keeps re-runs idempotent and
  preserves reviewer decisions across runs.
- Re-running checks never deletes a finding with a reviewer decision; it marks it `stale` if the
  rule no longer fires.
