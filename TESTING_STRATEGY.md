# Testing Strategy — ChainNCheck

The product's value is *correct findings*, so the centrepiece is a **seeded-defect evaluation**,
backed by conventional unit/integration/e2e tests.

## 1. Test pyramid

| Level | Scope | Tool | Gate |
|---|---|---|---|
| Unit | Check functions, formulas, unit conversion, chainage parsing, YAML loader | pytest + Hypothesis | every PR |
| Extractor | Fixture pages → expected facts + provenance | pytest (LLM responses replayed from cache) | every PR |
| Integration | Pipeline on a 20-page mini-DPR → findings in DB | pytest + docker services | every PR |
| Evaluation | Golden DPR(s) with planted defects → recall/precision | `eval/run.py` | every PR touching extract/checks/prompts; nightly with live LLM |
| API contract | OpenAPI schema diff; generated client compiles | openapi-typescript + tsc | every PR |
| UI | Components | Vitest + Testing Library | every PR |
| E2E | UF-1 full flow in browser | Playwright | pre-merge to main, pre-demo |
| Performance | 500-page DPR wall time; dashboard p95 | scripted run + timing | before demo |

## 2. Seeded-defect evaluation (golden DPR)

1. **Build**: synthetic DPR assembled from templates with a clean project model (`truth.json`).
2. **Plant**: `defects.yaml` lists mutations, each with the rule(s) expected to fire and location:
   ```yaml
   - id: D07
     mutate: structures_list.minor_bridges: 14   # BOQ has 13
     expect: [CONS-04]
     location: {doc: vol1, page: 212}
   - id: D12
     mutate: curve@km_38.4.radius_m: 180         # below R_min for 80 km/h
     expect: [GEOM-02]
   ```
3. **Generate** variants: clean (must yield ~0 Major/Critical), defected, and *scanned* (pages
   rasterized + noise) to test OCR path.
4. **Score**: a finding matches a defect if rule ID matches and location overlaps.
   - Recall = matched defects / planted defects (target ≥ 85 %)
   - Precision = matched findings / Major+Critical findings (target ≥ 80 %)
   - False-alarm rate on clean variant (target ≤ 3 Major/Critical)
   - Evidence accuracy: evidence page == planted page (target ≥ 95 %)
5. **Report**: per-rule table, saved to `eval/reports/<git-sha>.md`; CI fails on regression > 5 pts.

Plus a small **real-excerpt set** (public DPR excerpts) labelled by a domain member for extraction
accuracy (numeric facts ≥ 95 % exact after normalization).

## 3. Rule tests (required per check)

For every rule: ✅ pass case, ❌ fail case (asserts message, severity, evidence), ⚪ missing-input
case (asserts `unable_to_evaluate`), and boundary values (exactly at limit). Formula checks
(msa, R_min, BOQ arithmetic) get Hypothesis property tests.

## 4. LLM testing

- Responses cached by (input hash, prompt version, model); CI replays cache → deterministic.
- Nightly job runs live models on eval set to detect drift; cost tracked in Langfuse.
- Prompt change = new version string = must re-run eval and attach report to PR.
- Adversarial fixtures: values in footnotes, rotated tables, Hindi text, numbers with Indian
  grouping (`1,23,45,678`), ranges (`3.5–4.0 m`), chainage formats (`123+450`, `Km 123.450`).

## 5. Manual / UX testing

- Hallway test with 1–2 civil-engineering reviewers (or mentors): complete UF-1 unaided; note
  time and confusion points.
- Accessibility: axe scan on main screens; keyboard-only run of UF-1.

## 6. Test data policy

No confidential DPRs in the repo. Public excerpts stored with source URL. Synthetic data generated
by scripts in `eval/golden/` so it can be regenerated.
