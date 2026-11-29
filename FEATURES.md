# Features — ChainNCheck

Priority: **P0** = MVP, **P1** = should, **P2** = stretch. ★ = in the "top-25" checks kept under the
cut line ([SCOPE.md](SCOPE.md) §5).

## 1. Product features

| ID | Feature | Priority | Notes |
|---|---|---|---|
| F-01 | Project workspace (create, metadata, members) | P0 | |
| F-02 | Multi-file upload (PDF, XLSX), resumable, progress | P0 | |
| F-03 | Ingestion pipeline status (per file / per stage) | P0 | SSE updates |
| F-04 | Page classifier → DPR section map | P0 | Table-of-contents + LLM fallback |
| F-05 | Project Model extraction with provenance | P0 | Every fact: value, unit, page, bbox, confidence |
| F-06 | Fact review panel (edit/confirm low-confidence facts) | P0 | Edited facts re-trigger dependent checks |
| F-07 | Check engine (deterministic + LLM checks) | P0 | See §3 |
| F-08 | Findings dashboard (filters, sort, group by category/chainage) | P0 | |
| F-09 | Evidence viewer (PDF.js highlight, Excel cell view) | P0 | |
| F-10 | Reviewer actions & comment editing | P0 | Accept / Reject+reason / Edit / Manual |
| F-11 | Comment matrix export (XLSX/PDF) | P0 | |
| F-12 | Review summary for approver (risk score, counts, open criticals) | P1 | |
| F-13 | Chainage strip visualization | P1 | km-scale linear map |
| F-14 | Completeness scorecard (MoRTH 8-stage checklist) | P1 | |
| F-15 | Cost benchmarking panel | P1 | cost/km by lane config & terrain |
| F-16 | Ask-the-DPR grounded Q&A | P1 | citations mandatory |
| F-17 | Rule admin (YAML editor, thresholds, dry-run) | P1 | |
| F-18 | RBAC + audit log | P1 | |
| F-19 | Re-submission diff & comment closure | P2 | |
| F-20 | Drawing vision checks | P2 | TCS widths, GAD clearances |
| F-21 | GIS overlay (alignment vs. forest/water/OSM) | P2 | |

## 2. The Project Model (what we extract)

| Entity | Key fields |
|---|---|
| Project | name, NH number, state(s), start/end chainage, length (km), contract mode, lane config (existing → proposed), terrain mix, design speed |
| ChainageSegment | from_km, to_km, terrain, lane config, carriageway width, shoulder width, median width, ROW, bypass/realignment flag |
| HorizontalCurve | chainage, radius, superelevation, design speed |
| VerticalGrade | from/to chainage, gradient %, vertical curve length |
| Structure | type (major/minor bridge, culvert, ROB, RUB, VUP, PUP, LVUP, flyover), chainage, span arrangement, vertical clearance, new/widen/reconstruct |
| Junction | chainage, type (at-grade / grade-separated), roads crossing |
| TrafficSurvey | location, days counted, AADT, PCU, vehicle mix, growth rates, VDF, LDF, base year |
| PavementDesign | design life, design msa, CBR, layer thicknesses, code edition |
| BOQItem | item no, description, unit, qty, rate, amount, schedule/bill |
| CostAbstract | civil cost, contingency %, escalation %, supervision %, LA cost, utility cost, total project cost |
| Economics | EIRR, FIRR, NPV, sensitivity cases |
| Clearance | type (forest, wildlife, env, CRZ, railway GAD, defence), status, area |
| LandAcquisition | stage (3A/3D/3G), area ha, % acquired by segment |

## 3. Check catalogue

Each check has: `id`, `category`, `severity` default, `inputs` (facts), `logic`, `reference`.
Thresholds live in `rules/*.yaml` and are **defaults to be verified** against the current code
editions (flag `verify: true` until signed off).

### A. Completeness (COMP)

| ID | Check | Sev | ★ |
|---|---|---|---|
| COMP-01 | All mandatory DPR chapters present (per MoRTH RFP DPR checklist) | Major | ★ |
| COMP-02 | Mandatory annexures present: traffic count sheets, axle-load survey, soil/material investigation, hydrology, topographic survey | Major | ★ |
| COMP-03 | Required drawings present: plan & profile covering full length, TCS for each segment type, GAD for every listed structure | Major | ★ |
| COMP-04 | Clearances section lists status for forest, wildlife, environment, CRZ, railway, utilities | Major | ★ |
| COMP-05 | LA schedules present with area by village and notification stage | Major | |
| COMP-06 | Road safety audit (feasibility/DPR stage) included | Minor | |
| COMP-07 | Economic & financial analysis with sensitivity cases included | Minor | |
| COMP-08 | Unfilled placeholders (`XX`, `TBD`, `[ ]`, `Lorem`) detected | Minor | ★ |

### B. Cross-document consistency (CONS)

| ID | Check | Sev | ★ |
|---|---|---|---|
| CONS-01 | Project length equal across Executive Summary, Main Report, BOQ, Plan & Profile (tolerance configurable) | Critical | ★ |
| CONS-02 | Start/end chainage consistent across volumes | Major | ★ |
| CONS-03 | Chainage segments continuous — no gaps/overlaps | Major | ★ |
| CONS-04 | Structure counts by type match: structures list vs BOQ vs GADs vs summary | Critical | ★ |
| CONS-05 | Each structure's chainage & span consistent across list, GAD title block, BOQ | Major | |
| CONS-06 | Lane configuration / carriageway width consistent between design standards chapter and TCS | Major | ★ |
| CONS-07 | Total Project Cost identical across abstract, executive summary, economic analysis | Critical | ★ |
| CONS-08 | Traffic figures used in pavement design = traffic chapter outputs | Major | ★ |
| CONS-09 | Project name / NH number / state consistent everywhere (catches copy-paste from other DPRs) | Major | ★ |
| CONS-10 | Junction count/list consistent across report and drawings | Minor | |

### C. Geometric & capacity compliance (GEOM)

| ID | Check | Sev | ★ |
|---|---|---|---|
| GEOM-01 | Design speed appropriate for terrain class & road category (ruling/minimum per IRC:73 / IRC:SP:84 / SP:87 tables) | Major | ★ |
| GEOM-02 | Horizontal curve radius ≥ minimum for design speed: `R_min = V² / (127 (e + f))` with code values of e, f | Critical | ★ |
| GEOM-03 | Superelevation ≤ max allowed for terrain | Major | |
| GEOM-04 | Gradient ≤ ruling/limiting gradient for terrain | Major | ★ |
| GEOM-05 | Lane width, shoulder width, median width ≥ manual values for the lane configuration | Major | ★ |
| GEOM-06 | Vertical clearance at VUP/ROB/flyover ≥ required minimum | Critical | ★ |
| GEOM-07 | Lane addition justified: design-year PCU vs. capacity/LOS per IRC:64 / manual | Major | ★ |
| GEOM-08 | ROW width ≥ proposed cross-section footprint | Minor | |
| GEOM-09 | Minimum spacing between junctions / access control on access-controlled stretches | Minor | |

### D. Pavement design (PAVE)

| ID | Check | Sev | ★ |
|---|---|---|---|
| PAVE-01 | Recompute design traffic: `N = 365 · [(1+r)^n − 1] / r · A · D · F` (IRC:37) — compare with reported msa (tolerance) | Critical | ★ |
| PAVE-02 | Code edition cited is current (e.g. IRC:37-2018, not 2012) | Major | ★ |
| PAVE-03 | Design life ≥ minimum for road category | Major | |
| PAVE-04 | Subgrade CBR in design matches soil investigation annexure | Major | ★ |
| PAVE-05 | Layer thicknesses in design = TCS drawings = BOQ quantities (area × thickness ≈ volume) | Major | ★ |

### E. Quantity & cost (COST)

| ID | Check | Sev | ★ |
|---|---|---|---|
| COST-01 | BOQ arithmetic: qty × rate = amount; bill subtotals; abstract totals | Critical | ★ |
| COST-02 | Rate deviation vs SOR / benchmark rate > threshold (default ±15 %) | Major | ★ |
| COST-03 | Cost/km outside benchmark band for lane config & terrain | Major | ★ |
| COST-04 | Contingency, escalation, supervision % within norms | Minor | |
| COST-05 | Duplicate BOQ items (same description/chainage twice) | Major | |
| COST-06 | Quantity plausibility: earthwork vs. profile; pavement area vs. length × width | Major | |
| COST-07 | Units consistent (cum vs sqm vs MT) for item type | Minor | |

### F. Traffic & economics (ECON)

| ID | Check | Sev | ★ |
|---|---|---|---|
| ECON-01 | Traffic count duration meets requirement (e.g. 7-day continuous) & survey date not stale | Major | |
| ECON-02 | Growth rates within plausible range & justified (elasticity method) | Minor | |
| ECON-03 | EIRR ≥ hurdle rate (configurable) and sensitivity cases reported | Major | |
| ECON-04 | Base-year and opening-year consistency across traffic, economics, pavement | Minor | |

### G. Environment, land & clearances (ENV)

| ID | Check | Sev | ★ |
|---|---|---|---|
| ENV-01 | Forest / wildlife clearance status confirmed (not pending/TBD) — *GIS crossing check deferred to F-21* | Major | |
| ENV-02 | Tree-cutting count consistent between EIA and main report | Minor | |
| ENV-03 | LA % acquired meets threshold before award recommendation (configurable) | Major | |

### H. LLM narrative checks (NARR)

| ID | Check | Sev | ★ |
|---|---|---|---|
| NARR-01 | Internal contradictions between statements (e.g. "no bypass proposed" vs bypass chainages) | Major | |
| NARR-02 | Cited codes/circulars superseded (checked against KB edition table) | Major | |
| NARR-03 | Recommendations not supported by analysis (e.g. 6-lane recommended with 4-lane traffic) | Major | |
| NARR-04 | Foreign-project text detected (other NH / place names inconsistent with project) | Major | |

**Total: 50 checks (25 ★).**

### Product feature status (end of Phase 4)

Built: F-01…F-18 (F-16 Ask-the-DPR answers with an LLM only when one is configured; without it, it
returns the ranked passages and matching facts). Not built: F-19 re-submission diff, F-20 drawing vision
checks, F-21 GIS overlay.

### Implementation status (Phase 2)

46 rules are implemented (`rules/*.yaml`, `backend/core/checks/`). Not yet implemented: COMP-07, GEOM-09,
COST-06, ECON-04. NARR-01/03/04 need an LLM provider and report *not evaluated* without one. Thresholds
come from `kb/*.yaml` and are defaults marked `verify: true` until signed off by a domain engineer.

## 4. Severity definitions

| Severity | Meaning | Example |
|---|---|---|
| Critical | Safety / sanction-blocking / large cost impact | Curve radius below minimum; TPC mismatch |
| Major | Must be corrected before approval | Structure count mismatch; outdated code |
| Minor | Should be corrected; low impact | Unit inconsistency; missing minor annexure |
| Info | Observation for reviewer | Cost/km at top of band |

## 5. Finding format

```
[CONS-04] Critical · Structures · km 45+200 – km 61+000
Minor bridges: Structures list = 14, BOQ Bill 5 = 13, GADs found = 12.
Evidence: Vol I p.212 (table row 9) · BOQ.xlsx!Bill5!B44 · Vol IV drawings index p.3
Suggested comment: "Number of minor bridges differs across volumes (14/13/12). Consultant to reconcile and furnish GADs for all structures."
Confidence: 0.92
```
