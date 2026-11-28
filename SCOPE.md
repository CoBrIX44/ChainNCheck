# Scope — ChainNCheck

## 1. MVP (must demo)

**Input**
- PDF (digital + scanned) DPR volumes, up to ~1,000 pages total per project.
- Excel BOQ / cost abstract (`.xlsx`).

**Processing**
- Page classification into DPR sections.
- Text + table extraction, OCR fallback.
- AI extraction into the Project Model (metadata, chainage segments, TCS/lane config, design
  speed & terrain, traffic, pavement design, structures list, BOQ, cost abstract, clearances, LA).

**Checks** (target ≥ 40; categories in [FEATURES.md](FEATURES.md) §3)
- Completeness (MoRTH checklist), Cross-document consistency, Geometric & capacity compliance,
  Pavement design re-computation, BOQ arithmetic & rate deviation, Cost/km benchmark,
  Traffic/economic sanity, Clearance/LA status, LLM narrative checks (stale code editions,
  copy-paste from other projects, contradictions).

**UI**
- Project upload & processing status.
- Findings dashboard + filters.
- Evidence viewer (PDF highlight).
- Accept / Reject / Comment.
- Export comment matrix (XLSX, PDF).
- Chainage strip (basic).

**Platform**
- Single-tenant, `docker compose`, email/password auth with roles.

## 2. Stretch (if time permits)

- "Ask the DPR" grounded chat.
- Rule admin UI with dry-run.
- Re-submission diff & comment-closure tracking.
- Drawing checks via vision model (e.g. read TCS dimensions, GAD vertical clearance).
- Cross-check vs. satellite/OSM: alignment passes through water body / forest polygon.
- Hindi summary of findings.

## 3. Out of scope

- Native DWG/DXF/CAD parsing, 3D/BIM models.
- Integration with PM GatiShakti, INFRACON, e-Office, Bhoomi Rashi (documented as future APIs).
- Designing alternatives or auto-correcting the DPR.
- Multi-tenant SaaS, SSO, mobile app.
- Legal/contractual advice.

## 4. Constraints

- Hackathon timeline (assume **5–7 working days**; adjust cut line in [ROADMAP.md](ROADMAP.md)).
- IRC codes are copyrighted: KB holds clause IDs, paraphrased rules and parameter tables only.
- Must run on a single laptop/VM (16 GB RAM) for the demo.

## 5. Cut line policy

If behind schedule, cut in this order: Stretch → FR-13 Rule admin UI → FR-11 Q&A → chainage strip
polish → reduce check count to the 25 highest-value (marked ★ in FEATURES.md). Never cut:
evidence linking, comment-matrix export, seeded-defect evaluation.
