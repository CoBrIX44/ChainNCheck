# Threshold sign-off sheet (T-506)

Every numeric threshold or reference list the checks rely on, with where it lives and what it is based on.
All of them are **defaults marked `verify: true`** until a domain engineer checks them against the licensed,
current edition of the cited code or circular and signs below. Values are paraphrased parameters, not code text.

How to change a value: edit the YAML in `kb/` (or a rule's `params` in `rules/*.yaml`), re-run
`uv run pytest` and `uv run python ../eval/run.py`, then re-sign the row. Admins can also override a rule's
severity, params or enabled flag per deployment from **Rules** in the UI; overrides are versioned and audited.

Status legend: ☐ not reviewed · ✅ confirmed · ✏️ changed (note the new value) · ❌ reject / not applicable.

## 1. Geometric design — `kb/design_params.yaml`

Basis: IRC:SP:84 / IRC:73 (defaults). Used by GEOM-01…08.

| Parameter | Default | Used by | Status | Reviewer · date | Note |
|---|---|---|---|---|---|
| Design speed, plain (ruling / min), km/h | 100 / 80 | GEOM-01, 02 | ☐ | | |
| Design speed, rolling | 80 / 65 | GEOM-01, 02 | ☐ | | |
| Design speed, mountainous | 60 / 40 | GEOM-01, 02 | ☐ | | |
| Design speed, steep | 40 / 30 | GEOM-01, 02 | ☐ | | |
| Max superelevation, plain / rolling | 0.07 | GEOM-02, 03 | ☐ | | |
| Max superelevation, mountainous / steep | 0.10 | GEOM-02, 03 | ☐ | | |
| Side friction f in R_min = V² / 127(e + f) | 0.15 | GEOM-02 | ☐ | | |
| Gradient %, plain (ruling / limiting) | 2.5 / 3.3 | GEOM-04 | ☐ | | |
| Gradient %, rolling | 3.3 / 3.3 | GEOM-04 | ☐ | | |
| Gradient %, mountainous | 5.0 / 6.0 | GEOM-04 | ☐ | | |
| Gradient %, steep | 6.0 / 7.0 | GEOM-04 | ☐ | | |
| Lane width min, m | 3.5 | GEOM-05 | ☐ | | |
| Carriageway per direction min, m | 7.0 | GEOM-05 | ☐ | | |
| Paved shoulder min, m | 1.5 | GEOM-05 | ☐ | | |
| Earthen shoulder min, m | 2.0 | GEOM-05 | ☐ | | |
| Median min, m | 1.5 | GEOM-05 | ☐ | | |
| Vertical clearance VUP / flyover, m | 5.5 | GEOM-06 | ☐ | | |
| Vertical clearance PUP, m | 3.0 | GEOM-06 | ☐ | | |
| Vertical clearance LVUP, m | 4.0 | GEOM-06 | ☐ | | |
| Vertical clearance ROB over railway, m | 6.525 | GEOM-06 | ☐ | | Verify per railway GAD |
| 2-lane service volume (LOS B), PCU/day | 15 000 | GEOM-07 | ☐ | | |
| 4-lane service volume (LOS B), PCU/day | 40 000 | GEOM-07 | ☐ | | |
| Min design life flexible / rigid, years | 20 / 30 | PAVE-03 | ☐ | | |

## 2. Code editions — `kb/codes.yaml`

Basis: IRC publications catalogue. Used by PAVE-02 and NARR-02 (superseded edition cited).

| Code | Current edition (default) | Superseded editions | Status | Reviewer · date |
|---|---|---|---|---|
| IRC:37 (flexible pavements) | 2018 | 1970, 1984, 2001, 2012 | ☐ | |
| IRC:58 (rigid pavements) | 2015 | 1974, 1988, 2002, 2011 | ☐ | |
| IRC:73 (geometric design, rural) | 2023 | 1980 | ☐ | |
| IRC:64 (capacity, rural) | 1990 | — | ☐ | |
| IRC:SP:84 (4-laning manual) | 2019 | 2009, 2014 | ☐ | |
| IRC:SP:87 (6-laning manual) | 2019 | 2010, 2013 | ☐ | |
| IRC:SP:19 (survey and DPR preparation) | 2020 | 2001 | ☐ | |
| IRC:SP:30 (economic evaluation) | 2019 | 1993, 2009 | ☐ | |

## 3. Cost and economics — `kb/cost_benchmarks.yaml`

| Parameter | Default | Used by | Basis | Status | Reviewer · date |
|---|---|---|---|---|---|
| Civil cost / km bands, Rs crore (4-lane plain / rolling / mountainous) | 7–16 / 8–18 / 12–30 | COST-03 | **Synthetic** — replace with sanctioned-project data | ☐ | |
| Civil cost / km bands (6-lane) | 10–22 / 11–25 / 16–40 | COST-03 | **Synthetic** | ☐ | |
| Civil cost / km bands (2-lane) | 3–8 / 3.5–9 / 6–15 | COST-03 | **Synthetic** | ☐ | |
| Rate deviation vs SOR, % | 15 | COST-02 | Review practice | ☐ | |
| Contingencies max, % | 3.0 | COST-04 | MoRTH estimate norms (verify circular) | ☐ | |
| Supervision max, % | 3.0 | COST-04 | MoRTH estimate norms | ☐ | |
| Escalation max, % per annum | 5.0 | COST-04 | MoRTH estimate norms | ☐ | |
| EIRR hurdle, % | 12.0 | ECON-03 | IRC:SP:30 | ☐ | |
| Traffic growth rate plausible range, % | 2.0–10.0 | ECON-02 | IRC:108 | ☐ | |
| Classified count duration min, days | 7 | ECON-01 | IRC:SP:19 / IRC:9 | ☐ | |
| Land acquired before award min, % (area-weighted) | 80.0 | ENV-03 | MoRTH land-availability norm (verify circular) | ☐ | |
| BOQ unit families (keyword → allowed units) | see file | COST-07 | Internal consistency | ☐ | |

`kb/sor_synthetic.yaml` is a **made-up** schedule of rates for the golden test DPR only. A real deployment
must load the applicable state/MoRTH SOR before COST-02 is meaningful.

## 4. Rule tolerances — `rules/pavement.yaml`

| Rule | Parameter | Default | Basis | Status | Reviewer · date |
|---|---|---|---|---|---|
| PAVE-01 design traffic (msa) re-computation | tolerance, % | 10 | IRC:37-2018 formula; tolerance is review practice | ☐ | |
| PAVE-04 design CBR vs soil investigation | tolerance, % points | 0.5 | IRC:37 | ☐ | |
| PAVE-05 BOQ pavement quantity vs thickness × area | tolerance, % | 10 | Internal consistency | ☐ | |

## 5. Completeness checklist — `kb/checklist.yaml`

Basis: MoRTH DPR RFP checklist (DPR stage), condensed. Used by COMP-01…06 and ENV-01.

| Item | Default | Status | Reviewer · date |
|---|---|---|---|
| Required chapters | 15 (executive summary … conclusions) | ☐ | |
| Road safety audit chapter | required | ☐ | |
| Required annexures | traffic counts, axle load survey, soil/material investigation | ☐ | |
| Required drawings | plan & profile, typical cross sections | ☐ | |
| GAD required for | major/minor bridge, box culvert, VUP, PUP, LVUP, ROB, RUB, flyover | ☐ | |
| Clearances to report | forest, wildlife, environment, CRZ, utilities; railway if ROB/RUB | ☐ | |

## Sign-off

| Role | Name | Signature | Date |
|---|---|---|---|
| Domain engineer (highways) | | | |
| Reviewer lead | | | |

When every threshold a rule uses is signed, set `verify: false` on that rule in `rules/*.yaml`; the "threshold to
verify" badge on its findings comes from that flag. Set the KB file's `verify:` to `false` once all of its rows
are signed.
