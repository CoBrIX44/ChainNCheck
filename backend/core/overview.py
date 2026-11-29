"""Project overview for the reviewer/approver dashboard: chainage strip data, completeness scorecard
and cost benchmark. Pure: works from a ReviewContext (project model + page inventory + KB)."""

from __future__ import annotations

import re
from typing import Any

from core.checks.cost import cost_benchmark
from core.checks.util import fnum, param, struct_type, where
from core.engine.context import ReviewContext


def _extent(ctx: ReviewContext) -> tuple[float | None, float | None]:
    m = ctx.model
    a, b = fnum(m.canonical("project.start_km")), fnum(m.canonical("project.end_km"))
    if a is None or b is None:
        froms = [fnum(m.canonical("segment.from_km", s)) for s in m.entity_ids("segment")]
        tos = [fnum(m.canonical("segment.to_km", s)) for s in m.entity_ids("segment")]
        fs, ts = [x for x in froms if x is not None], [x for x in tos if x is not None]
        a = a if a is not None else (min(fs) if fs else None)
        b = b if b is not None else (max(ts) if ts else None)
    return a, b


def strip(ctx: ReviewContext) -> dict[str, Any]:
    m = ctx.model
    start, end = _extent(ctx)

    def v(key: str, ent: str) -> Any:
        return m.value(key, ent)

    segments = [
        {
            "id": s,
            "from_km": fnum(m.canonical("segment.from_km", s)),
            "to_km": fnum(m.canonical("segment.to_km", s)),
            "terrain": v("segment.terrain", s),
            "design_speed": fnum(m.canonical("segment.design_speed", s)),
            "bypass": bool(v("segment.bypass", s)),
        }
        for s in m.entity_ids("segment")
    ]
    structures = [
        {
            "id": s,
            "type": struct_type(v("structure.type", s)) or "other",
            "label": v("structure.type", s),
            "chainage": fnum(m.canonical("structure.chainage", s)),
            "span": v("structure.span", s),
            "vertical_clearance_m": fnum(m.canonical("structure.vertical_clearance_m", s)),
        }
        for s in m.entity_ids("structure")
    ]
    curves = [
        {
            "id": c,
            "chainage": fnum(m.canonical("curve.chainage", c)),
            "radius_m": fnum(m.canonical("curve.radius_m", c)),
            "design_speed": fnum(m.canonical("curve.design_speed", c)),
        }
        for c in m.entity_ids("curve")
    ]
    grades = [
        {
            "id": g,
            "from_km": fnum(m.canonical("grade.from_km", g)),
            "to_km": fnum(m.canonical("grade.to_km", g)),
            "gradient_pct": fnum(m.canonical("grade.gradient_pct", g)),
        }
        for g in m.entity_ids("grade")
    ]
    clearances = [
        {
            "id": c,
            "type": v("clearance.type", c),
            "status": v("clearance.status", c),
            "from_km": fnum(m.canonical("clearance.from_km", c)),
            "to_km": fnum(m.canonical("clearance.to_km", c)),
        }
        for c in m.entity_ids("clearance")
        if m.canonical("clearance.from_km", c) is not None
    ]

    def by(key: str):  # type: ignore[no-untyped-def]
        return lambda x: x[key]

    return {
        "start_km": start,
        "end_km": end,
        "segments": sorted(
            (s for s in segments if s["from_km"] is not None and s["to_km"] is not None), key=by("from_km")
        ),
        "structures": sorted((s for s in structures if s["chainage"] is not None), key=by("chainage")),
        "curves": sorted((c for c in curves if c["chainage"] is not None), key=by("chainage")),
        "grades": sorted(
            (g for g in grades if g["from_km"] is not None and g["to_km"] is not None), key=by("from_km")
        ),
        "clearances": clearances,
    }


def completeness(ctx: ReviewContext) -> dict[str, Any]:
    """Checklist items with present/absent and where each was found."""
    secs = ctx.sections()
    dpr = param(ctx, "checklist", "dpr", default={})
    items: list[dict[str, Any]] = []

    def section_item(group: str, key: str, label: str) -> None:
        refs = secs.get(key, [])
        items.append(
            {
                "group": group,
                "key": key,
                "label": label,
                "present": bool(refs),
                "where": f"{refs[0].doc} p.{refs[0].page}" if refs else None,
            }
        )

    for key, label in dpr.get("required_sections", {}).items():
        section_item("Chapters", key, label)
    if dpr.get("road_safety_section"):
        section_item("Chapters", dpr["road_safety_section"], "Road safety audit")
    for key, label in dpr.get("required_annexures", {}).items():
        section_item("Annexures", key, label)
    for key, label in dpr.get("required_drawings", {}).items():
        section_item("Drawings", key, label)

    # a GAD for every structure that needs one
    m = ctx.model
    needs = set(dpr.get("gad_required_for", []))
    listed = [s for s in m.entity_ids("structure") if struct_type(m.value("structure.type", s)) in needs]
    gads = set(m.entity_ids("gad"))
    have = [s for s in listed if s in gads]
    items.append(
        {
            "group": "Drawings",
            "key": "gad_coverage",
            "label": f"GADs for listed structures ({len(have)}/{len(listed)})",
            "present": bool(listed) and len(have) == len(listed),
            "where": None if not listed else ", ".join(s for s in listed if s not in gads)[:120] or None,
            "missing": [s for s in listed if s not in gads],
        }
    )

    types = [str(m.value("clearance.type", c, default="")).lower() for c in m.entity_ids("clearance")]
    for label, pattern in dpr.get("required_clearances", {}).items():
        hit = next(
            (
                c
                for c in m.entity_ids("clearance")
                if re.search(pattern, str(m.value("clearance.type", c, default="")).lower())
            ),
            None,
        )
        f = m.canonical("clearance.status", hit) if hit else None
        name = label.upper() if len(label) <= 3 else label.title()  # CRZ, not "Crz"
        items.append(
            {
                "group": "Clearances",
                "key": f"clearance_{label}",
                "label": f"{name} clearance status",
                "present": hit is not None,
                "where": where(f) if f else None,
            }
        )
    _ = types
    present = sum(1 for i in items if i["present"])
    return {
        "items": items,
        "present": present,
        "total": len(items),
        "score": round(present / len(items), 3) if items else None,
    }


def overview(ctx: ReviewContext) -> dict[str, Any]:
    cost = cost_benchmark(ctx)
    if cost is not None:
        f = cost.pop("fact")
        cost["where"] = where(f) if f is not None else None
    m = ctx.model
    return {
        "project": {
            "name": m.value("project.name"),
            "nh_number": m.value("project.nh_number"),
            "lane_config": m.value("project.lane_config"),
            "length_km": fnum(m.canonical("project.length_km")),
            "tpc_cr": fnum(m.canonical("cost.tpc_cr")) or fnum(m.canonical("project.tpc_cr")),
            "eirr_pct": fnum(m.canonical("economics.eirr_pct")) or fnum(m.canonical("project.eirr_pct")),
        },
        "strip": strip(ctx),
        "completeness": completeness(ctx),
        "cost": cost,
    }
