from __future__ import annotations

import re
from collections.abc import Iterator

from core.checks.util import fnum, km, param
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Result, Rule, fail, unable
from core.extract.facts import Fact

_UNCONFIRMED = re.compile(
    r"\b(tbd|tba|pending|applied|to be|awaited|under (process|consideration)|not yet|proposed)\b", re.I
)


@check("clearance_status_confirmed")
def clearance_status_confirmed(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    for cid in m.entity_ids("clearance"):
        c = m.entity("clearance", cid)
        if "type" not in c or "status" not in c:
            continue
        ctype, status = str(c["type"].value), str(c["status"].value)
        if not re.search(r"forest|wildlife", ctype, re.I) or not _UNCONFIRMED.search(status):
            continue
        a, b = fnum(c.get("from_km")), fnum(c.get("to_km"))
        yield fail(
            [c["status"]],
            key=cid,
            chainage=(a, b),
            type=ctype,
            status=status,
            where=f" for {km(a)} to {km(b)}" if a is not None else "",
        )


@check("trees_consistent")
def trees_consistent(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    report = m.canonical("env.trees_to_cut")
    boq = next(
        (
            m.canonical("boq_item.qty", i)
            for i in m.entity_ids("boq_item")
            if re.search(r"\btrees?\b", str(m.value("boq_item.description", i, default="")), re.I)
        ),
        None,
    )
    if fnum(report) is None or fnum(boq) is None:
        return
    if abs(fnum(report) - fnum(boq)) > 0.5:  # type: ignore[operator]
        yield fail([report, boq], key="trees", report=f"{fnum(report):,.0f}", boq=f"{fnum(boq):,.0f}")


@check("la_progress")
def la_progress(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    rows: list[tuple[float, float, Fact]] = []
    for v in m.entity_ids("land"):
        area, pct = m.canonical("land.area_ha", v), m.canonical("land.acquired_pct", v)
        a, p = fnum(area), fnum(pct)
        if a is not None and p is not None and pct is not None:
            rows.append((a, p, pct))
    if not rows:
        yield unable("no village-wise land acquisition status was found")
        return
    total = sum(a for a, _, _ in rows)
    weighted = sum(a * p for a, p, _ in rows) / total if total else 0.0
    minimum = param(ctx, "cost", "la_acquired_min_pct", default=80.0)
    if weighted < minimum:
        worst = sorted(rows, key=lambda r: r[1])[:3]
        yield fail([f for _, _, f in worst], key="la", pct=f"{weighted:.1f}", minimum=minimum)
