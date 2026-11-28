"""Score a list of findings against planted defects (expected.json).

Finding format (what the pipeline must emit for evaluation):

    {
      "rule_id": "CONS-01",
      "severity": "critical" | "major" | "minor" | "info",
      "evidence": [{"doc": "vol1_main_report.pdf", "page": 3},
                   {"doc": "boq.xlsx", "cell": "Abstract!B2"}],
      "chainage_from": 12.5, "chainage_to": 12.8          # optional, km
    }

A finding detects a defect when its rule_id is in the defect's `expect` list AND its location
matches: any evidence item on the same doc within +/-1 page (or the same sheet for xlsx), or an
overlapping chainage range (+/-0.5 km), or the defect has no recorded location.

Metrics
  recall    = detected defects / planted defects
  precision = TP findings / (TP findings + FP findings), where FP counts only unmatched
              major/critical findings (minor/info noise is reported but not penalised);
              findings whose rule is `tolerated` by a defect are neutral.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BLOCKING = {"critical", "major"}
PAGE_TOL = 1
CHAINAGE_TOL_KM = 0.5


def _sheet(cell: str | None) -> str | None:
    return cell.split("!")[0] if cell else None


def _loc_match(finding: dict, defect: dict) -> bool:
    locs = defect.get("locations") or []
    has_ch = defect.get("chainage_from") is not None
    if not locs and not has_ch:
        return True
    for ev in finding.get("evidence") or []:
        for loc in locs:
            if ev.get("doc") != loc.get("doc"):
                continue
            if loc.get("page") is None and loc.get("cell") is None:
                return True  # e.g. a missing drawing: right volume is enough
            if (
                loc.get("page") is not None
                and ev.get("page") is not None
                and abs(ev["page"] - loc["page"]) <= PAGE_TOL
            ):
                return True
            if loc.get("cell") and _sheet(ev.get("cell")) == _sheet(loc["cell"]):
                return True
    if has_ch and finding.get("chainage_from") is not None:
        a0, a1 = defect["chainage_from"], defect.get("chainage_to") or defect["chainage_from"]
        b0 = finding["chainage_from"]
        b1 = finding.get("chainage_to") if finding.get("chainage_to") is not None else b0
        return b0 <= a1 + CHAINAGE_TOL_KM and a0 <= b1 + CHAINAGE_TOL_KM
    return False


@dataclass
class Score:
    planted: int
    detected: dict[str, dict] = field(default_factory=dict)  # defect id -> finding
    tp: list[dict] = field(default_factory=list)
    fp: list[dict] = field(default_factory=list)
    tolerated: list[dict] = field(default_factory=list)
    duplicates: list[dict] = field(default_factory=list)
    noise: list[dict] = field(default_factory=list)  # unmatched minor/info

    @property
    def recall(self) -> float:
        return len(self.detected) / self.planted if self.planted else 1.0

    @property
    def precision(self) -> float:
        denom = len(self.tp) + len(self.fp)
        return len(self.tp) / denom if denom else (1.0 if not self.planted else 0.0)

    @property
    def false_alarms(self) -> int:
        return len(self.fp)


_SEV_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def score(findings: list[dict], expected: list[dict]) -> Score:
    s = Score(planted=len(expected))
    ordered = sorted(findings, key=lambda f: _SEV_ORDER.get(f.get("severity", "info"), 9))
    for f in ordered:
        rid = f.get("rule_id")
        hit = next(
            (d for d in expected if d["id"] not in s.detected and rid in d["expect"] and _loc_match(f, d)),
            None,
        )
        if hit:
            s.detected[hit["id"]] = f
            s.tp.append(f)
        elif any(rid in d["expect"] and _loc_match(f, d) for d in expected):
            s.duplicates.append(f)
        elif any(rid in d.get("tolerated", []) for d in expected):
            s.tolerated.append(f)
        elif f.get("severity") in BLOCKING:
            s.fp.append(f)
        else:
            s.noise.append(f)
    return s
