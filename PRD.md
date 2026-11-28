# PRD — ChainNCheck

**Status:** Draft v0.1 · **Owner:** Team ChainNCheck · **Date:** 2026-11-28

## 1. Background

DPR review is the gate between a consultant's design and a sanctioned NH project. Reviewers face
huge, multi-volume documents, tight timelines, and checks that are repetitive (arithmetic,
cross-referencing, code-table lookups) yet high-stakes. Missed defects become cost/time overruns.
See [PROJECT.md](PROJECT.md) for domain context.

## 2. Personas

| Persona | Who | Goals | Pain today |
|---|---|---|---|
| **Reviewer (primary)** | Engineer at MoRTH RO / NHAI PIU / NHIDCL, or Independent/Authority Engineer | Find every material defect quickly; issue a defensible comment matrix | Manual cross-checking across volumes; re-doing calculations; looking up code tables |
| **Approver** | Zonal head / Member / Director who signs off | See risk at a glance; know what's unresolved | No summary of review quality or open issues |
| **Consultant QA** | DPR consultant's internal QA lead | Self-check before submission to avoid rejections | Discover inconsistencies only after reviewer comments |
| **Rule Admin** | Senior domain engineer | Add/update checks when codes/circulars change | Knowledge lives in people's heads |

## 3. Goals

- G1. Cut first-pass review effort for a DPR by **≥ 60 %**.
- G2. Catch the defect classes reviewers care about: missing items, inconsistency, code
  non-compliance, quantity/cost anomalies.
- G3. Every finding is **verifiable in < 30 s** via linked evidence.
- G4. Domain engineers can add or tune a check **without a code deploy** (YAML).

## 4. Non-goals

- Replacing the reviewer's judgment or auto-approving DPRs.
- Producing designs (we check designs, we don't create them).
- Full CAD (DWG) parsing in the MVP — drawings are handled as PDFs.
- Integration with live government systems (PM GatiShakti, INFRACON, e-Office) in the MVP.

## 5. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Create a project and upload a DPR package: multiple PDFs (text or scanned) and Excel BOQ/estimate files | P0 |
| FR-2 | Auto-classify each document/page into DPR sections (Main Report, Traffic, Pavement, Structures, BOQ, Drawings, LA, EIA…) | P0 |
| FR-3 | OCR scanned pages; extract tables (BOQ, structure lists, traffic counts) | P0 |
| FR-4 | Extract a structured **Project Model**: metadata, chainage segments, lane config, design speed, terrain, traffic, pavement design inputs/outputs, structures list, BOQ items, cost abstract, clearances, LA status — each value with source page, bbox and confidence | P0 |
| FR-5 | Run the check library ([FEATURES.md](FEATURES.md) §3) and produce findings with severity (Critical / Major / Minor / Info), evidence, rule ID and code reference | P0 |
| FR-6 | Findings dashboard: filter by category, severity, volume, chainage, status | P0 |
| FR-7 | Evidence viewer: side-by-side PDF page with highlighted bbox + extracted value + rule explanation | P0 |
| FR-8 | Reviewer actions: Accept / Reject (false positive, with reason) / Edit / Add manual comment | P0 |
| FR-9 | Export comment matrix (XLSX + PDF) in the standard "Sl. No · Volume · Page · Chainage · Observation · Reference · Consultant reply" format | P0 |
| FR-10 | Chainage strip visualization with structures, curves, gradients and findings | P1 |
| FR-11 | "Ask the DPR" — grounded Q&A over the DPR and code KB with citations | P1 |
| FR-12 | Completeness scorecard against the MoRTH 8-stage checklist | P1 |
| FR-13 | Rule admin: view/edit YAML rules, thresholds, code edition; dry-run on a project | P1 |
| FR-14 | Re-submission diff: compare revised DPR to previous; show which comments were addressed | P2 |
| FR-15 | Cost benchmarking vs. historical cost/km bands by lane config & terrain | P1 |
| FR-16 | Role-based access (Reviewer, Approver, Consultant, Admin) and audit log | P1 |

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Performance | 500 pages processed end-to-end in < 10 min on a single worker; dashboard loads < 2 s |
| Accuracy | Seeded-defect recall ≥ 85 %, precision ≥ 80 %; numeric extraction accuracy ≥ 95 % on golden set |
| Explainability | 100 % of findings have ≥ 1 evidence item (page + bbox or cell) |
| Determinism | Re-running checks on unchanged input yields identical findings (LLM temperature 0 + cache) |
| Security | Documents stored encrypted at rest; no data used for model training; provider pluggable for on-prem |
| Auditability | Every reviewer action and rule version recorded |
| Usability | A first-time reviewer completes the core flow without training |
| Portability | `docker compose up` brings up the whole stack |

## 7. Success metrics

- Time to first-pass review (baseline: manual estimate from reviewers interviewed; target −60 %).
- Seeded-defect recall/precision (see [TESTING_STRATEGY.md](TESTING_STRATEGY.md)).
- False-positive rate as marked by reviewers (target < 20 %).
- % of findings accepted into the final comment matrix.

## 8. Assumptions

- Hackathon data = public/sample DPR excerpts + a **synthetic golden DPR** we build with planted defects.
- Team has (or will paraphrase from) licensed IRC codes; the KB stores clause references and
  parameter tables, not redistributed full text.
- Cloud LLM (Claude) use is acceptable for the hackathon demo on non-confidential samples.

## 9. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Poor scan quality / complex tables | Layout-aware parser + OCR fallback; table-specific extraction; confidence scores gate rule execution |
| LLM hallucinated values | Schema-constrained extraction, value must be found verbatim on cited page (verification pass), confidence threshold |
| Code thresholds wrong/outdated | Thresholds versioned per code edition in YAML; "verify" flag; domain review |
| Too many false positives → reviewer distrust | Severity calibration, suppress low-confidence, one-click "not an issue" with learning log |
| Limited real DPRs | Synthetic golden DPR + public excerpts |
| Data sensitivity | Provider adapter for on-prem model; PII-free logs |

## 10. Open questions

1. Hackathon duration and judging criteria (affects scope cut line in [SCOPE.md](SCOPE.md)).
2. Will organizers provide sample DPRs? Which state/corridor?
3. Is a standard comment-matrix template mandated by MoRTH/NHAI we should match exactly?
4. Cloud LLM permitted for the demo, or must it run offline?
