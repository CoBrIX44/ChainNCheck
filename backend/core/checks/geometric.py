"""Geometric and capacity compliance against KB parameters (defaults to verify; see kb/design_params.yaml)."""

from __future__ import annotations

from collections.abc import Iterator

from core.checks.util import fnum, km, param, segment_at, struct_type, terrain_at
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Result, Rule, Severity, fail, unable


@check("design_speed_terrain")
def design_speed_terrain(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    table = param(ctx, "design", "design_speed_kmph", default={})
    segs = m.entity_ids("segment")
    if not segs:
        yield unable("no homogeneous sections (terrain / design speed) were found")
        return
    for sid in segs:
        s = m.entity("segment", sid)
        if "terrain" not in s or fnum(s.get("design_speed")) is None:
            continue
        terrain = str(s["terrain"].value).lower()
        limits = table.get(terrain)
        if not limits:
            continue
        v = fnum(s["design_speed"])
        a, b = fnum(s.get("from_km")), fnum(s.get("to_km"))
        rng = f"{km(a)} to {km(b)}"
        if v < limits["minimum"]:
            yield fail(
                [s["design_speed"], s["terrain"]],
                key=sid,
                chainage=(a, b),
                speed=v,
                terrain=terrain,
                range=rng,
                level="minimum",
                limit=limits["minimum"],
            )
        elif v < limits["ruling"]:
            yield fail(
                [s["design_speed"], s["terrain"]],
                key=sid,
                chainage=(a, b),
                severity="minor",
                speed=v,
                terrain=terrain,
                range=rng,
                level="ruling",
                limit=limits["ruling"],
            )


@check("curve_radius")
def curve_radius(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    curves = m.entity_ids("curve")
    if not curves:
        yield unable("no horizontal curve data were found")
        return
    f_side = param(ctx, "design", "side_friction_f", default=0.15)
    emax = param(ctx, "design", "superelevation_max", default={})
    for cid in curves:
        c = m.entity("curve", cid)
        r, ch = fnum(c.get("radius_m")), fnum(c.get("chainage"))
        if r is None or ch is None:
            continue
        seg = segment_at(ctx, ch)
        speed = fnum(c.get("design_speed")) or fnum(seg.get("design_speed"))
        terrain = terrain_at(ctx, ch)
        if speed is None or terrain not in emax:
            continue
        e = emax[terrain]
        rmin = speed**2 / (127 * (e + f_side))
        if r < rmin - 1e-6:
            yield fail(
                [c["radius_m"], c.get("design_speed") or seg.get("design_speed")],
                key=cid,
                chainage=(ch, ch),
                computed={"r_min": round(rmin, 1)},
                id=cid,
                at=km(ch),
                radius=f"{r:g}",
                rmin=f"{rmin:.0f}",
                speed=f"{speed:g}",
                e=e,
                f=f_side,
            )


@check("superelevation_max")
def superelevation_max(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    emax = param(ctx, "design", "superelevation_max", default={})
    for cid in m.entity_ids("curve"):
        c = m.entity("curve", cid)
        e, ch = fnum(c.get("superelevation")), fnum(c.get("chainage"))
        if e is None or ch is None:
            continue
        if e > 1:  # given in percent
            e = e / 100
        terrain = terrain_at(ctx, ch)
        if terrain in emax and e > emax[terrain] + 1e-9:
            yield fail(
                [c["superelevation"]],
                key=cid,
                chainage=(ch, ch),
                id=cid,
                at=km(ch),
                e=e,
                emax=emax[terrain],
                terrain=terrain,
            )


@check("gradient_limit")
def gradient_limit(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    grades = m.entity_ids("grade")
    if not grades:
        yield unable("no vertical profile (gradient) data were found")
        return
    limits = param(ctx, "design", "gradient_pct", default={})
    for gid in grades:
        g = m.entity("grade", gid)
        val, a, b = fnum(g.get("gradient_pct")), fnum(g.get("from_km")), fnum(g.get("to_km"))
        if val is None or a is None:
            continue
        terrain = terrain_at(ctx, a, g.get("terrain"))
        if terrain not in limits:
            continue
        lim = limits[terrain]["ruling"]
        if abs(val) > lim + 1e-9:
            sev: Severity | None = "critical" if abs(val) > limits[terrain]["limiting"] + 1e-9 else None
            yield fail(
                [g["gradient_pct"]],
                key=gid,
                chainage=(a, b),
                severity=sev,
                grade=f"{val:g}",
                range=f"{km(a)} to {km(b)}",
                limit=lim,
                terrain=terrain,
            )


_DIM_LABEL = {
    "lane_w": "Lane width",
    "carriageway_w": "Carriageway width (per direction)",
    "paved_shoulder_w": "Paved shoulder width",
    "earthen_shoulder_w": "Earthen shoulder width",
    "median_w": "Median width",
}


@check("cross_section_minimum")
def cross_section_minimum(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    minima = param(ctx, "design", "cross_section_min_m", default={})
    found = False
    for dim, minimum in minima.items():
        f = m.canonical(f"design.{dim}")
        v = fnum(f)
        if v is None:
            continue
        found = True
        if v < minimum - 1e-9:
            yield fail([f], key=dim, dim=_DIM_LABEL.get(dim, dim), value=f"{v:g}", minimum=minimum)
    if not found:
        yield unable("no cross-section dimensions were found in the design standards")


@check("vertical_clearance")
def vertical_clearance(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    req = param(ctx, "design", "vertical_clearance_min_m", default={})
    for et in ("structure", "gad"):
        for sid in m.entity_ids(et):
            vc = m.canonical(f"{et}.vertical_clearance_m", sid)
            t = m.canonical(f"{et}.type", sid) or m.canonical("structure.type", sid)
            st = struct_type(t.value) if t is not None else None
            if fnum(vc) is None or st not in req:
                continue
            ch = fnum(m.canonical(f"{et}.chainage", sid))
            if fnum(vc) < req[st] - 1e-9:
                yield fail(
                    [vc],
                    key=sid,
                    chainage=(ch, ch),
                    id=sid,
                    type=st.upper() if st else "?",
                    at=km(ch),
                    vc=f"{fnum(vc):g}",
                    req=req[st],
                )


@check("lane_need")
def lane_need(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    config = str(m.value("project.lane_config", default="")).lower()
    if not any(w in config for w in ("4-lane", "four", "6-lane", "six")):
        return
    pcus = [f for s in m.entity_ids("station") if (f := m.canonical("station.aadt_pcu", s)) is not None]
    if not pcus:
        yield unable("no base-year traffic (PCU) by count station was found")
        return
    top = max(pcus, key=lambda f: float(f.value))
    threshold = param(ctx, "design", "traffic_pcu_per_day", "two_lane_los_b", default=15000)
    if float(top.value) < threshold:
        yield fail([top], key="lane_need", pcu=f"{float(top.value):,.0f}", threshold=f"{threshold:,}")


@check("row_footprint")
def row_footprint(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    cw, ps, es, md, row = (
        fnum(m.canonical(f"design.{k}"))
        for k in ("carriageway_w", "paved_shoulder_w", "earthen_shoulder_w", "median_w", "row_w")
    )
    if cw is None or ps is None or es is None or md is None or row is None:
        return
    footprint = 2 * (cw + ps + es) + md
    if row < footprint:
        yield fail([m.canonical("design.row_w")], key="row", row=row, footprint=f"{footprint:g}")
