# Demo script — ChainNCheck (3 minutes)

A live walkthrough of UF-1 on the golden test DPR. Backup: the recorded video
(`frontend/demo-video/chainncheck-demo.webm`, re-record any time with `pnpm demo:record`).

## Setup (before the session)

```powershell
cd backend
uv run python ../eval/golden/build.py --scanned      # golden DPR (fictional NH-1099, 135 pages, 20 planted defects)
uv run alembic upgrade head
uv run python -m app.seed_demo --decisions            # demo users + processed project; password in data/demo-credentials.txt
uv run uvicorn app.main:app --port 8000
```
```powershell
cd frontend
pnpm dev                                              # http://localhost:3000
```
Sign in as `reviewer@example.com` for the walkthrough and as `admin@example.com` for the rules page. Keep a
second, empty project ready so the upload can be shown live (or upload into a new project; processing
takes about 15 s for the digital copy).

## Script

| Time | Show | Say |
|---|---|---|
| 0:00 | Projects page | "A DPR is thousands of pages across volumes. Reviewers cross-check by hand. ChainNCheck reads the whole package and pins every finding to a chainage, a page and a code clause." |
| 0:15 | New project → drop the 4 files → **Start review** | "Report, annexures, drawings — digital or scanned — and the BOQ workbook. Parsing, OCR, section classification, extraction, then 46 checks." Point at the live per-volume progress. |
| 0:35 | **Overview** tab | "Readiness is indicative — the approver decides. Completeness: it found every chapter, but the GAD for culvert CUL-17 is missing." Point at *GADs for listed structures (39/40) — missing: CUL-17*. |
| 0:55 | Chainage strip: hover a structure, a curve; click the red pin at km 38+400 | "The whole corridor km by km: sections, structures, curves, gradients, clearances, findings." |
| 1:10 | **GEOM-02** finding with the page highlight | "Curve C-09: 180 m radius, minimum for 80 km/h is 229 m, computed from the IRC formula. Every number is clickable back to the page." Press **a** to accept — show the undo toast. |
| 1:30 | Search **CONS-01** → evidence tabs | "The defects that cost money are disagreements between volumes: the executive summary says 49.6 km, the BOQ and chainages say 48.6. We don't pick a winner — we show both sources." Click the BOQ tab: cell B2 in the sheet. |
| 1:50 | Search **COST-01** | "BOQ arithmetic: item 4.03 is off by Rs 1.25 crore. The cell is highlighted in the actual workbook." |
| 2:05 | **Facts** tab → Design standards → paved shoulder | "Every extracted value is reviewable. Correct the 1.0 m paved shoulder to 1.5 m and the checks re-run: four findings resolve." *(skip if short on time)* |
| 2:20 | **Ask** tab: "What is the total project cost?" | "Answers come only from this DPR. Without an LLM it returns the passages and facts — and here it surfaces two different TPCs: Rs 943 crore vs 906 crore." |
| 2:40 | **Comment matrix** → PDF | "The output reviewers already use: Sl. No, volume, page, chainage, observation, reference, consultant's reply." |
| 2:50 | Close | "On our golden DPR: 20 of 20 planted defects found, zero false alarms, digital and scanned. Rules are YAML, thresholds versioned and marked for sign-off. Runs on one machine, LLM optional." |

## Planted defects to mention (all detected)

CONS-01 length 49.6 vs 48.6 km · CONS-04 9 vs 8 minor bridges · CONS-07 TPC 943 vs 906 crore ·
GEOM-02 curve radius 180 m · GEOM-04 gradient 4.1 % · GEOM-06 VUP clearance 5.0 m · PAVE-01 98 vs 124 msa ·
PAVE-02 IRC:37-2012 superseded · COST-01 BOQ arithmetic · COST-02 WMM rate +35 % vs SOR · COMP-03 missing GAD.
Full list: `eval/golden/defects.yaml`; scores: `uv run python ../eval/run.py`.

## Honest answers to likely questions

- **Real DPRs?** Built and measured on a synthetic DPR with planted defects (built by the same team that wrote
  the checks). Next step is a pilot on real past DPRs with reviewers.
- **Thresholds?** Defaults from IRC/MoRTH, every one marked `verify` until signed off (see `THRESHOLDS.md`).
- **LLM?** Optional. Checks are deterministic; LLMs only extract or review narrative, and anything they say must
  quote the page verbatim or it is discarded. Can run on-prem.
- **Speed?** About 0.7 min per 500 digital pages and 3.6 min per 500 scanned pages on an 8-core laptop
  (`uv run python ../eval/perf.py`).

## If something goes wrong

- Processing slow / stuck → switch to the pre-seeded project from `seed_demo`.
- Browser issue → play the backup video.
- API down → `uv run uvicorn app.main:app --port 8000`; the UI recovers on reload.
