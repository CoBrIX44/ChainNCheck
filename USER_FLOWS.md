# User Flows — ChainNCheck

## UF-1 Reviewer: first-pass review of a new DPR (core demo flow)

```mermaid
flowchart LR
  A[Login] --> B[New Project]
  B --> C[Upload DPR PDFs + BOQ.xlsx]
  C --> D[Processing screen<br/>parse · OCR · classify · extract · check]
  D --> E{Low-confidence facts?}
  E -- yes --> F[Fact review panel<br/>confirm / correct values]
  F --> G
  E -- no --> G[Findings dashboard]
  G --> H[Open finding]
  H --> I[Evidence viewer<br/>PDF highlight + rule + clause]
  I --> J{Decision}
  J -- Accept --> K[Edit suggested comment]
  J -- Reject --> L[Reason: false positive / not applicable]
  K --> G
  L --> G
  G --> M[Export comment matrix XLSX/PDF]
```

**Steps**
1. Reviewer creates a project (name, NH no., stage: Feasibility / DPR).
2. Drags in volumes; system detects file types; shows per-file progress.
3. Pipeline stages stream live: *Parsing → OCR → Classifying sections → Extracting facts → Running checks*.
4. If key facts (length, chainage, lane config, design speed, TPC) are low-confidence, reviewer is
   asked to confirm them first — these gate many checks.
5. Dashboard shows counts by severity/category, the chainage strip, and a sortable findings list.
6. Reviewer opens a finding → sees the page with highlighted value(s), the rule in plain language,
   computed vs. reported values, and the code reference.
7. Accept (optionally edit comment) / Reject with reason / add manual comment from any page.
8. Export the comment matrix.

**Success:** under 30 minutes from upload to exported matrix for a 500-page DPR.

## UF-2 Reviewer: add a manual observation

Evidence viewer → select text/area on any page → "Add observation" → choose category & severity →
type comment → saved as a manual finding with that evidence.

## UF-3 Approver: decide on a DPR

Login → Projects list (risk badge per project) → Review summary: open Criticals/Majors, completeness
score, cost/km vs. benchmark, reviewer progress → drill into any Critical → "Return to consultant" /
"Recommend for approval" (status only; no external integration).

## UF-4 Consultant QA: self-check before submission

Same as UF-1 but with the *Consultant* role: findings are visible, export is a "pre-submission QA
report"; reviewer-only features (approve/return) are hidden.

## UF-5 Rule admin: tune a check

Rules page → select `GEOM-04` → edit YAML threshold (e.g. gradient for hilly terrain) and code
edition → "Dry run" on a chosen project → diff of findings (new / removed) → Save (new rule version,
audit logged).

## UF-6 Ask the DPR (P1)

Chat panel → "What is the design msa for the main carriageway and how was it derived?" → answer
with citations (Vol II p.88, Table 5.3) → "Create finding from this" button.

## UF-7 Re-submission (P2)

Upload revised DPR to same project → system aligns old and new → each previous comment marked
*Addressed / Partially / Not addressed* with evidence → new findings flagged as *New in R1*.

## Error / edge flows

| Situation | Behaviour |
|---|---|
| Password-protected or corrupt PDF | File marked failed with reason; others continue |
| Scanned page OCR confidence low | Page flagged; facts from it get low confidence |
| Required fact not found | Dependent checks emit `Info: could not evaluate — <fact> not found` (never silently pass) |
| LLM provider unavailable | Deterministic checks still run; LLM checks queued for retry |
| Very large upload | Chunked upload; processing parallelized per document |
