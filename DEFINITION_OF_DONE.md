# Definition of Done — ChainNCheck

## 1. Any task
- [ ] Code merged to `main` via PR; CI green (lint, types, tests, build).
- [ ] Tests added/updated for the change; no skipped tests without a linked task.
- [ ] No secrets, confidential DPRs, or full IRC text committed.
- [ ] Relevant docs updated (FEATURES / ARCHITECTURE / DATABASE / TASKS checkbox).

## 2. A check (rule)
- [ ] YAML entry with id, category, severity, inputs, params, message, comment_template, reference.
- [ ] Thresholds in YAML/KB, not code; `verify` flag set until domain sign-off.
- [ ] Pass, fail, missing-input, and boundary tests.
- [ ] Planted defect in golden DPR that the check detects in `eval`.
- [ ] Every failing result attaches evidence (page+bbox or sheet+cell).
- [ ] Suggested comment reads as a formal reviewer observation.

## 3. An extractor
- [ ] Pydantic schema; facts carry page, bbox/cell, quote, confidence, extractor version.
- [ ] Fixture tests for digital + scanned page.
- [ ] Eval extraction accuracy for its keys ≥ 95 % (golden) — or gap documented.
- [ ] Prompt (if any) versioned in `prompts/`; LLM cache fixtures committed.

## 4. A UI feature
- [ ] Matches DESIGN_SYSTEM tokens/components; works at 1280 px.
- [ ] Loading, empty, and error states.
- [ ] Keyboard accessible; AA contrast; no color-only meaning.
- [ ] Uses generated API types.
- [ ] Covered by component test or the UF-1 Playwright test.

## 5. Demo / release
- [ ] `docker compose up` from clean clone works on a 16 GB machine. — *covered by the CI `compose` job; not yet run locally*
- [x] Eval on golden DPR: recall ≥ 85 %, precision ≥ 80 %, clean-variant false alarms ≤ 3. — *100 % / 100 % / 0, digital and scanned*
- [x] 500-page DPR processed in < 10 min. — *3.6 min scanned, 0.7 min digital (8-core; `eval/perf.py`)*
- [x] UF-1 Playwright e2e green.
- [x] 100 % of findings in the demo project have clickable evidence. — *27/27; the 3 NARR checks without an LLM show as Not Evaluated*
- [ ] Comment matrix exports open correctly in Excel and as PDF.
- [ ] Demo thresholds signed off by domain member (T-506).
- [ ] Demo script rehearsed; backup recording available. — *script in `DEMO.md`, recording via `pnpm demo:record`; rehearsal pending*
