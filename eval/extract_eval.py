"""Extraction accuracy on the golden DPR (milestone M1: >= 90 % of key facts, with provenance).

    cd backend
    uv run python ../eval/golden/build.py --scanned
    uv run python ../eval/extract_eval.py                    # clean (digital)
    uv run python ../eval/extract_eval.py --variant clean_scanned
    uv run python ../eval/extract_eval.py --min-accuracy 0.9

Ground truth comes from truth.json (written by the generator), NOT from backend code. For every
expected (key, entity) the pipeline's *canonical* value is compared with the truth:
  found      — some fact exists for (key, entity)
  correct    — canonical value equals truth (numbers within tolerance, text normalised)
  provenance — canonical fact has a page+bbox (PDF) or a cell (workbook)
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "eval" / "golden" / "out"
REPORTS = ROOT / "eval" / "reports"

TYPE_LABEL = {
    "major_bridge": "major bridge",
    "minor_bridge": "minor bridge",
    "box_culvert": "box culvert",
    "vup": "vehicular underpass (vup)",
    "pup": "pedestrian underpass (pup)",
    "rob": "road over bridge (rob)",
}


@dataclass
class Expect:
    group: str
    key: str
    entity: str | None
    value: Any
    mode: str = "eq"  # eq | contains
    tol: float = 1e-6


def expectations(t: dict) -> list[Expect]:
    E: list[Expect] = []
    p, x, tr, pv = t["project"], t["cross_section"], t["traffic"], t["pavement"]

    def add(group: str, key: str, value: Any, entity: str | None = None, mode: str = "eq", tol: float = 1e-6):
        if value is not None:
            E.append(Expect(group, key, entity, value, mode, tol))

    add("project", "project.name", "Devgarh - Kanakpur", mode="contains")
    add("project", "project.nh_number", p["nh_number"])
    add("project", "project.state", p["state"])
    add("project", "project.start_km", p["start_km"])
    add("project", "project.end_km", p["end_km"])
    add("project", "project.length_km", p["length_km"])
    add("project", "project.lane_config", "4-lane", mode="contains")
    add("project", "project.tpc_cr", round(t["cost"]["tpc"] / 1e7, 2), tol=0.006)
    add("project", "project.eirr_pct", t["economics"]["eirr_pct"])
    counts: dict[str, int] = {}
    for s in t["structures"]:
        counts[s["type"]] = counts.get(s["type"], 0) + 1
    for k, n in counts.items():
        add("structure_counts", f"structures.count.{k}", n)
    for k in ("lane_w", "carriageway_w", "paved_shoulder_w", "earthen_shoulder_w", "median_w", "row_w"):
        add("design", f"design.{k}", x[k])
    add("design", "design.design_speed.plain", 100)
    add("design", "design.design_speed.rolling", 80)
    for s in t["segments"]:
        for f in ("from_km", "to_km", "terrain", "design_speed"):
            add("segments", f"segment.{f}", s[f], s["id"])
    for c in t["curves"]:
        for f in ("chainage", "radius_m", "superelevation", "design_speed"):
            add("curves", f"curve.{f}", c[f], c["id"])
    for g in t["grades"]:
        for f in ("from_km", "to_km", "gradient_pct"):
            add("grades", f"grade.{f}", g[f], g["id"])
    for s in t["structures"]:
        add("structures", "structure.chainage", s["chainage"], s["id"])
        add("structures", "structure.type", TYPE_LABEL[s["type"]], s["id"])
        add("structures", "structure.span", s["span_arrangement"], s["id"])
        add("structures", "structure.vertical_clearance_m", s["vertical_clearance_m"], s["id"])
        add("structures", "structure.proposal", s["proposal"], s["id"])
        add("drawings", "gad.chainage", s["chainage"], s["id"])
    n_sheets = len([k for k in range(int(p["start_km"]), int(p["end_km"]) + 1) if k < p["end_km"]])
    for i in range(1, n_sheets + 1):
        add("drawings", "pp_sheet.from_km", float(i - 1), f"PP-{i:02d}")
        add("drawings", "pp_sheet.to_km", min(float(i), p["end_km"]), f"PP-{i:02d}")
    for i in range(1, 4):
        add("drawings", "tcs.carriageway_w", x["carriageway_w"], f"TCS-{i:02d}")
    for st in tr["stations"]:
        for f in ("location_km", "days", "aadt_veh", "aadt_pcu"):
            add("traffic", f"station.{f}", st[f], st["id"])
    add("traffic", "traffic.cvpd", tr["cvpd_design"])
    add("traffic", "traffic.growth_rate_pct", tr["growth_rate"] * 100)
    add("traffic", "traffic.base_year", tr["base_year"])
    add("pavement", "pavement.cvpd", tr["cvpd_design"])
    add("pavement", "pavement.design_msa", pv["design_msa"])
    add("pavement", "pavement.cbr", pv["cbr"])
    add("pavement", "pavement.code_ref", pv["code_ref"])
    add("pavement", "pavement.design_life_yr", pv["design_life_yr"])
    add("pavement", "pavement.vdf", tr["vdf"])
    add("pavement", "pavement.ldf", tr["ldf"])
    for i, layer in enumerate(pv["layers"], 1):
        add("pavement", "layer.thickness_mm", layer["mm"], str(i))
    for s in t["soil_samples"]:
        add("soil", "soil_sample.chainage", s["chainage"], s["id"])
        add("soil", "soil_sample.cbr", s["cbr"], s["id"])
    add("soil", "soil.avg_cbr", 8.0)
    for i, c in enumerate(t["clearances"], 1):
        add("clearances", "clearance.status", c["status"], str(i))
    for land in t["land"]:
        add("land", "land.area_ha", land["area_ha"], land["village"])
        add("land", "land.acquired_pct", land["acquired_pct"], land["village"])
        add("land", "land.stage", land["stage"], land["village"])
    add("cost", "cost.tpc_cr", round(t["cost"]["tpc"] / 1e7, 2), tol=0.006)
    add("cost", "economics.tpc_cr", round(t["cost"]["tpc"] / 1e7, 2), tol=0.006)
    add("cost", "economics.eirr_pct", t["economics"]["eirr_pct"])
    add("cost", "boq.project_length_km", p["length_km"])
    for b in t["boq"]:
        add("boq", "boq_item.qty", b["qty"], b["item_no"])
        add("boq", "boq_item.rate_rs", b["rate"], b["item_no"])
        add("boq", "boq_item.amount_rs", b["amount"], b["item_no"], tol=0.01)
        add("boq", "boq_item.unit", b["unit"], b["item_no"])
    add("environment", "env.trees_to_cut", t["trees_to_cut"])
    return E


def _norm(v: Any) -> str:
    return " ".join(str(v).lower().split())


def matches(exp: Expect, got: Any) -> bool:
    if exp.mode == "contains":
        return _norm(exp.value) in _norm(got)
    if isinstance(exp.value, bool) or isinstance(got, bool):
        return exp.value == got
    if isinstance(exp.value, int | float):
        try:
            return abs(float(got) - float(exp.value)) <= max(exp.tol, 1e-6 * abs(float(exp.value)))
        except (TypeError, ValueError):
            return False
    return _norm(exp.value) == _norm(got)


def evaluate(variant: str) -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "backend"))
    from core.pipeline import extract_package  # type: ignore[import-not-found]

    pkg = GOLDEN / variant
    truth = json.loads((pkg / "truth.json").read_text(encoding="utf-8"))
    res = extract_package(pkg)
    exps = expectations(truth)
    rows = []
    for e in exps:
        f = res.model.canonical(e.key, e.entity)
        found = f is not None
        correct = found and matches(e, f.value)
        prov = found and ((f.page is not None and f.bbox is not None) or f.cell is not None)
        rows.append(
            {
                "group": e.group,
                "key": e.key,
                "entity": e.entity,
                "expected": e.value,
                "got": f.value if f else None,
                "found": found,
                "correct": correct,
                "provenance": prov,
                "where": (f.doc, f.page or f.cell) if f else None,
            }
        )
    return {"variant": variant, "rows": rows, "n_facts": len(res.facts)}


def summarize(result: dict[str, Any]) -> tuple[str, float]:
    rows = result["rows"]
    n = len(rows)
    acc = sum(r["correct"] for r in rows) / n
    lines = [
        f"# Extraction eval - {result['variant']}",
        "",
        f"- Expected values: {n} · facts emitted: {result['n_facts']}",
        f"- Found: {sum(r['found'] for r in rows) / n:.1%} · **Correct: {acc:.1%}** · "
        f"With provenance: {sum(r['provenance'] for r in rows) / n:.1%}",
        "",
        "| Group | Expected | Correct | Found |",
        "|---|---|---|---|",
    ]
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    for g, rs in groups.items():
        lines.append(
            f"| {g} | {len(rs)} | {sum(r['correct'] for r in rs) / len(rs):.0%} | "
            f"{sum(r['found'] for r in rs) / len(rs):.0%} |"
        )
    bad = [r for r in rows if not r["correct"]]
    if bad:
        lines += ["", "## Misses", "", "| Key | Entity | Expected | Got | Where |", "|---|---|---|---|---|"]
        lines += [
            f"| {r['key']} | {r['entity'] or ''} | {r['expected']} | {r['got']} | {r['where'] or ''} |"
            for r in bad
        ]
    return "\n".join(lines) + "\n", acc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", default="clean")
    ap.add_argument("--min-accuracy", type=float)
    args = ap.parse_args(argv)
    if not (GOLDEN / args.variant / "truth.json").exists():
        print(
            f"missing golden variant {args.variant!r} - run ../eval/golden/build.py --scanned",
            file=sys.stderr,
        )
        return 2
    result = evaluate(args.variant)
    md, acc = summarize(result)
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"extract-{args.variant}.md"
    out.write_text(md, encoding="utf-8")
    print("\n".join(md.splitlines()[2 : 4 + len({r["group"] for r in result["rows"]}) + 3]))
    print(f"report: {out}")
    if args.min_accuracy is not None and acc < args.min_accuracy:
        print(f"FAILED: accuracy {acc:.1%} < {args.min_accuracy:.0%}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
