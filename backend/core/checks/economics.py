from __future__ import annotations

from collections.abc import Iterator

from core.checks.util import fnum, param
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Result, Rule, fail, unable


@check("count_duration")
def count_duration(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    stations = m.entity_ids("station")
    if not stations:
        yield unable("no traffic count stations were found")
        return
    minimum = param(ctx, "cost", "min_count_days", default=7)
    for sid in stations:
        d = m.canonical("station.days", sid)
        if fnum(d) is not None and fnum(d) < minimum:
            loc = fnum(m.canonical("station.location_km", sid))
            yield fail([d], key=sid, chainage=(loc, loc), id=sid, days=f"{fnum(d):g}", minimum=minimum)


@check("growth_rate_range")
def growth_rate_range(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    g = ctx.model.canonical("traffic.growth_rate_pct") or ctx.model.canonical("pavement.growth_rate_pct")
    if fnum(g) is None:
        yield unable("adopted traffic growth rate was not found")
        return
    lo, hi = param(ctx, "cost", "growth_rate_pct_range", default=[2.0, 10.0])
    if not lo <= fnum(g) <= hi:
        yield fail([g], key="growth", g=f"{fnum(g):g}", lo=lo, hi=hi)


@check("eirr_hurdle")
def eirr_hurdle(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    e = ctx.model.canonical("economics.eirr_pct") or ctx.model.canonical("project.eirr_pct")
    if fnum(e) is None:
        yield unable("EIRR was not found")
        return
    hurdle = param(ctx, "cost", "eirr_hurdle_pct", default=12.0)
    if fnum(e) < hurdle:
        yield fail([e], key="eirr", eirr=f"{fnum(e):g}", hurdle=hurdle)
