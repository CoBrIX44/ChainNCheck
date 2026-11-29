# Roadmap — ChainNCheck

Assumes a **7-day** hackathon build (compress proportionally if shorter; cut line in
[SCOPE.md](SCOPE.md) §5). Task IDs refer to [TASKS.md](TASKS.md).

## Phase 0 — Foundation (Day 1, morning)
- Repo scaffold, docker compose, DB migrations, auth stub, CI lint/test.
- **Golden DPR v0**: assemble a ~150-page synthetic DPR (+ BOQ.xlsx) and a `defects.yaml` with
  20 planted defects. *Built first so every later phase is measured.*
- **Milestone M0:** `docker compose up` → API health, web shell, eval harness prints 0 % recall.

## Phase 1 — Ingestion & extraction (Day 1 pm – Day 3)
- Upload, page split, parse, OCR fallback, page classifier.
- Extractors: project metadata, chainage segments, structures list, BOQ (xlsx + PDF tables),
  traffic & pavement design, cost abstract, clearances.
- Fact verifier + Project Model builder + chainage index.
- **M1:** golden DPR → ≥ 90 % of key facts extracted with provenance. ✅ *Achieved: 100 % digital, 99.8 % scanned (664 values).*

## Phase 2 — Check engine (Day 3 – Day 5)
- Rule loader/runner, findings composer, dedupe.
- Implement ★ top-25 checks first (COMP, CONS, GEOM, PAVE, COST), then remaining.
- KB parameter tables for codes used.
- **M2:** eval recall ≥ 70 % on golden DPR. ✅ *Achieved: 100 % recall, 100 % precision, 0 clean false alarms (digital and scanned). Caveat: checks written by the same team that planted the defects — needs real / independently seeded DPRs.*

## Phase 3 — Reviewer UI (Day 4 – Day 6, parallel with Phase 2)
- Upload + pipeline status, findings dashboard, evidence viewer, actions, comment matrix export.
- Fact review panel.
- **M3:** full UF-1 flow works end-to-end in the browser. ✅ *Verified manually in the browser and by the Playwright UF-1 test (CI).*

## Phase 4 — AI depth & differentiation (Day 5 – Day 6)
- NARR checks (LLM with citations), chainage strip, completeness scorecard, cost benchmark.
- Ask-the-DPR (if time).
- **M4:** eval recall ≥ 85 %, precision ≥ 80 %. ✅ *100 % / 100 % on digital and scanned golden DPRs; overview, chainage strip, Ask-the-DPR and rule admin shipped (Phase 4).*

## Phase 5 — Hardening & demo (Day 7)
- Performance pass (500 pages < 10 min), error states, seed demo project.
- Pitch deck, 3-minute demo script, recorded fallback video.
- **M5:** Demo-ready; DoD release checklist green. *In progress: perf, error states, seeder, demo script, recording and deck done; open items are threshold sign-off (THRESHOLDS.md), Excel/PDF open check, local compose run and rehearsal.*

## Post-hackathon (pilot path)

| Horizon | Items |
|---|---|
| 0–3 months | Pilot with one NHAI PIU / MoRTH RO on real past DPRs; calibrate thresholds with domain experts; Rule admin UI; on-prem LLM |
| 3–6 months | Re-submission diff & comment closure; drawing vision checks; GIS overlay (forest/water/eco-sensitive zones); Hindi UI |
| 6–12 months | Integrations: PM GatiShakti NMP (alignment layers), INFRACON (consultant records), e-Office; historical cost database for benchmarking; learning from reviewer accept/reject decisions |
