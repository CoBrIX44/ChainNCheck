from __future__ import annotations

import re
from collections.abc import Iterator

from core.checks.util import fnum, param, where
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Result, Rule, fail, unable
from core.extract.facts import Fact

_CODE = re.compile(r"(IRC\s*:\s*(?:SP\s*:\s*)?\d{1,3})\s*-\s*(\d{4})", re.I)


def design_msa(cvpd: float, growth_pct: float, years: float, ldf: float, vdf: float) -> float:
    """IRC:37: N = 365 x [(1+r)^n - 1] / r x A x D x F, in million standard axles."""
    r = growth_pct / 100
    factor = years if r == 0 else ((1 + r) ** years - 1) / r
    return 365 * factor * cvpd * ldf * vdf / 1e6


def parse_code(text: str) -> tuple[str, int] | None:
    m = _CODE.search(text)
    if not m:
        return None
    return re.sub(r"\s+", "", m.group(1).upper()), int(m.group(2))


def superseded(ctx: ReviewContext, code: str, year: int) -> int | None:
    """Current edition year if `code-year` is superseded, else None."""
    info = param(ctx, "codes", code)
    if not info:
        return None
    current = int(info["current"])
    return current if year < current or year in info.get("superseded", []) else None


@check("msa_recompute")
def msa_recompute(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    get = {
        k: m.canonical(k)
        for k in ("pavement.design_msa", "pavement.design_life_yr", "pavement.vdf", "pavement.ldf")
    }
    get["cvpd"] = m.canonical("pavement.cvpd") or m.canonical("traffic.cvpd")
    get["growth"] = m.canonical("pavement.growth_rate_pct") or m.canonical("traffic.growth_rate_pct")
    missing = [k for k, f in get.items() if fnum(f) is None]
    if missing:
        yield unable(f"pavement design inputs not found: {', '.join(missing)}")
        return
    A, r, n = fnum(get["cvpd"]), fnum(get["growth"]), fnum(get["pavement.design_life_yr"])
    D, F = fnum(get["pavement.ldf"]), fnum(get["pavement.vdf"])
    reported = fnum(get["pavement.design_msa"])
    computed = design_msa(A, r, n, D, F)  # type: ignore[arg-type]
    delta = (reported - computed) / computed * 100  # type: ignore[operator]
    if abs(delta) > rule.params.get("tolerance_pct", 10):
        yield fail(
            [
                get["pavement.design_msa"],
                get["cvpd"],
                get["growth"],
                get["pavement.vdf"],
                get["pavement.ldf"],
            ],
            key="msa",
            computed={"msa": round(computed, 1), "delta_pct": round(delta, 1)},
            reported=f"{reported:g}",
            recomputed=round(computed, 1),
            delta=delta,
            A=f"{A:g}",
            r=f"{r:g}",
            n=f"{n:g}",
            D=f"{D:g}",
            F=f"{F:g}",
        )


@check("pavement_code_current")
def pavement_code_current(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    refs = ctx.model.all("pavement.code_ref")
    if not refs:
        yield unable("the code used for pavement design was not found")
        return
    by_cited: dict[str, tuple[str, list[Fact]]] = {}
    for f in refs:
        p = parse_code(str(f.value))
        if p and (cur := superseded(ctx, *p)):
            cited = f"{p[0]}-{p[1]}"
            by_cited.setdefault(cited, (f"{p[0]}-{cur}", []))[1].append(f)
    for cited, (current, facts) in by_cited.items():
        yield fail(facts, key=cited, cited=cited, current=current)


@check("design_life")
def design_life(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    f = ctx.model.canonical("pavement.design_life_yr")
    if fnum(f) is None:
        return
    minimum = param(ctx, "design", "min_design_life_yr", "flexible", default=20)
    if fnum(f) < minimum:
        yield fail([f], key="life", life=f"{fnum(f):g}", minimum=minimum)


@check("cbr_supported")
def cbr_supported(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    design = m.canonical("pavement.cbr")
    if fnum(design) is None:
        yield unable("design subgrade CBR was not found")
        return
    avg = m.canonical("soil.avg_cbr")
    samples = [
        f for s in m.entity_ids("soil_sample") if fnum(f := m.canonical("soil_sample.cbr", s)) is not None
    ]
    if fnum(avg) is not None:
        measured, ev = fnum(avg), [avg]
    elif samples:
        measured = sum(fnum(f) for f in samples) / len(samples)  # type: ignore[misc]
        ev = samples[:3]
    else:
        yield unable("no subgrade CBR test results were found")
        return
    if fnum(design) > measured + rule.params.get("tolerance_pct_points", 0.5):
        yield fail([design, *ev], key="cbr", design=f"{fnum(design):g}", measured=f"{measured:.1f}")


_LAYER_BOQ = [
    ("bituminous concrete|\\bbc\\b", "bituminous concrete"),
    ("dense bituminous|\\bdbm\\b", "dense bituminous|\\bdbm\\b"),
    ("wet mix|\\bwmm\\b", "wet mix|\\bwmm\\b"),
    ("granular sub-?base|\\bgsb\\b", "granular sub-?base|\\bgsb\\b"),
]


@check("pavement_quantities")
def pavement_quantities(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    length = fnum(m.canonical("project.length_km")) or fnum(m.canonical("boq.project_length_km"))
    cw, ps = fnum(m.canonical("design.carriageway_w")), fnum(m.canonical("design.paved_shoulder_w"))
    if None in (length, cw, ps) or not m.entity_ids("layer") or not m.entity_ids("boq_item"):
        return
    area = length * 1000 * 2 * (cw + ps)  # type: ignore[operator]
    items = {i: m.entity("boq_item", i) for i in m.entity_ids("boq_item")}
    tol = rule.params.get("tolerance_pct", 10)
    for lid in m.entity_ids("layer"):
        lay = m.entity("layer", lid)
        if "name" not in lay or fnum(lay.get("thickness_mm")) is None:
            continue
        name = str(lay["name"].value).lower()
        for layer_pat, boq_pat in _LAYER_BOQ:
            if not re.search(layer_pat, name):
                continue
            match = [
                (i, it)
                for i, it in items.items()
                if "description" in it
                and "qty" in it
                and re.search(boq_pat, str(it["description"].value).lower())
                and str(it["unit"].value if "unit" in it else "").lower() in ("cum", "m3", "cu.m")
            ]
            if len(match) != 1:
                break
            iid, it = match[0]
            expected = area * fnum(lay["thickness_mm"]) / 1000  # type: ignore[operator]
            boq = fnum(it["qty"])
            delta = (boq - expected) / expected * 100  # type: ignore[operator]
            if abs(delta) > tol:
                yield fail(
                    [it["qty"], lay["thickness_mm"]],
                    key=iid,
                    layer=lay["name"].value,
                    boq=f"{boq:,.0f}",
                    expected=f"{expected:,.0f}",
                    mm=f"{fnum(lay['thickness_mm']):g}",
                    area=f"{area:,.0f}",
                    delta=delta,
                    where=where(it["qty"]),
                )
            break
