# ChainNCheck — AI-assisted DPR Review for National Highway Projects

> *Chain*age-aware *Check*s: every finding is pinned to a chainage, a page, and a code clause.

## 1. Problem statement (hackathon)

> Identify innovative, AI-enabled solutions for automating the checks involved in the review and
> validation of Detailed Project Reports (DPRs) for National Highway projects.

A DPR for an NH project is a multi-volume submission (often 2,000–10,000 pages) prepared by a
consultant and reviewed by MoRTH / NHAI / NHIDCL engineers before sanction. It typically contains:

| Volume / part | Typical contents |
|---|---|
| Main Report | Project background, alignment options, surveys, traffic study & forecast, design standards, pavement design, structures, cost estimate, economic/financial analysis |
| Design Report | Geometric design, pavement design (IRC:37 / IRC:58), hydrology, structures, junctions, road safety |
| Drawings | Plan & profile, typical cross-sections (TCS), GADs of bridges/culverts/ROBs/VUPs, junction layouts |
| BOQ & Estimate | Bill of quantities, rate analysis, abstract of cost, Schedules B/C (EPC/HAM) |
| Land & Clearances | LA schedules (3A/3D/3G), forest/wildlife/environment/CRZ clearance status, utility shifting |
| EIA / SIA | Environment and social impact, R&R, tree-cutting |

MoRTH's DPR RFP defines an **8-stage DPR checklist** (Inception → Feasibility → LA & Clearances →
DPR → …) and reviewers check submissions against IRC codes, MoRTH specifications/circulars and
NHAI standards. Today this is mostly manual: reviewers flip between volumes, re-do arithmetic,
cross-check chainages across drawings and BOQ, and look up code tables by hand. Errors that slip
through surface later as change-of-scope claims, cost overruns, and delays.

**Context:** NHAI has reportedly deployed an in-house AI tool (mid-2026) that checks Schedule B/C
quantities and specs against IRC/MoRTH norms. That validates the need — our solution must go
further, not duplicate it (see §4).

## 2. What we are building

**ChainNCheck** ingests a DPR package (PDF / scanned PDF / Excel BOQ), turns it into a structured,
chainage-indexed project model, runs a library of **explainable checks** over it, and gives the
reviewer a findings workspace where every issue links to the exact page, the extracted value, and
the rule/code clause that it violates. Reviewers accept / reject / comment, and export an official
**comment matrix** back to the consultant.

```
DPR PDFs + BOQ.xlsx ─► Parse & OCR ─► AI Extraction ─► Project Model (chainage-indexed)
                                                           │
                       Code KB (IRC/MoRTH) ─► Check Engine ┤  deterministic rules + LLM checks
                                                           ▼
                                   Findings (severity · evidence · clause) ─► Reviewer ─► Comment matrix
```

## 3. Core idea in one sentence

**Let the LLM read, let the rules judge, let the human decide.** LLMs do extraction and fuzzy
reasoning; numeric/code compliance is done by deterministic, testable rules; every output carries
evidence so a reviewer can verify it in seconds.

## 4. Differentiators

1. **Cross-document consistency** — the largest class of real DPR defects is *disagreement between
   volumes* (project length, structure counts, lane config, cost totals). We build one project model
   and diff every source against it.
2. **Chainage strip view** — a linear, km-by-km visual of the corridor showing structures, curves,
   gradients, LA status and findings. Gaps/overlaps in chainage are caught automatically.
3. **Explainable by construction** — no finding without (page, bbox, extracted value, rule, clause).
4. **Rules as data** — checks are YAML + small Python functions, editable by domain engineers;
   thresholds are versioned per code edition.
5. **Seeded-defect evaluation** — we measure recall/precision against a golden DPR with planted
   errors, so we can *prove* the tool works in the demo.
6. **Sovereign-ready** — LLM provider is an adapter (cloud Claude for the hackathon, on-prem open
   model option) since DPRs are government documents.

## 5. Hackathon success criteria

- Upload a sample DPR and get a findings report in **< 10 min** for ~500 pages.
- **≥ 40 checks** implemented across 7 categories (see [FEATURES.md](FEATURES.md)).
- On the seeded-defect golden DPR: **recall ≥ 85 %, precision ≥ 80 %**.
- 100 % of findings carry clickable evidence.
- Live demo: upload → dashboard → drill into finding → accept → export comment matrix.

## 6. Document index

| Doc | Purpose |
|---|---|
| [PRD.md](PRD.md) | Personas, requirements, metrics |
| [SCOPE.md](SCOPE.md) | MVP vs stretch vs out of scope |
| [FEATURES.md](FEATURES.md) | Feature list + full check catalogue |
| [USER_FLOWS.md](USER_FLOWS.md) | End-to-end user journeys |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, pipeline, AI strategy |
| [TECH_STACK.md](TECH_STACK.md) | Technologies and why |
| [DATABASE.md](DATABASE.md) | Data model / schema |
| [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) | UI tokens and components |
| [AGENTS.md](AGENTS.md) | Instructions for coding agents + runtime AI agents |
| [ROADMAP.md](ROADMAP.md) | Phases and milestones |
| [TASKS.md](TASKS.md) | Actionable task backlog |
| [TESTING_STRATEGY.md](TESTING_STRATEGY.md) | How we verify correctness |
| [DEFINITION_OF_DONE.md](DEFINITION_OF_DONE.md) | Quality gates |

## 7. Glossary

| Term | Meaning |
|---|---|
| DPR | Detailed Project Report |
| MoRTH / NHAI / NHIDCL | Ministry of Road Transport & Highways / National Highways Authority of India / NH & Infrastructure Development Corp. |
| IRC | Indian Roads Congress (publishes design codes, e.g. IRC:37 flexible pavement, IRC:73 geometric design, IRC:SP:84 4-laning manual, IRC:SP:87 6-laning manual, IRC:64 capacity) |
| Chainage | Distance along the alignment, written `km 123+450` |
| TCS | Typical Cross Section |
| GAD | General Arrangement Drawing |
| BOQ | Bill of Quantities |
| SOR | Schedule of Rates |
| PCU / AADT | Passenger Car Units / Annual Average Daily Traffic |
| msa | Million standard axles (pavement design traffic) |
| VUP / PUP / ROB | Vehicular / Pedestrian Underpass, Road Over Bridge |
| EPC / HAM / BOT | Contract modes |
| EIRR / FIRR | Economic / Financial internal rate of return |
| LA 3A/3D/3G | Land-acquisition notification stages under the NH Act |

## 8. Research sources

- MoRTH, *RFP Document for DPR* (incl. Appendix VII, 8-stage DPR checklist) — https://morth.gov.in/sites/default/files/RFP_Document_for_DPR.pdf
- MoRTH, *Invitation of public comments on DPR RFP concept note* (2025) — https://morth.nic.in/sites/default/files/circulars_document/1-SR-Invitation%20of%20Public%20comments%20on%20DPR%20RFP%20concept%20Note.pdf
- Construction World, *NHAI uses in-house AI to flag highway project issues* — https://www.constructionworld.in/transport-infrastructure/highways-and-roads-infrastructure/nhai-uses-in-house-ai-to-flag-highway-project-issues/93482

> Code clause numbers and thresholds in these docs are **starting defaults to be verified** against
> the team's licensed copies of the current IRC/MoRTH editions before the demo.
