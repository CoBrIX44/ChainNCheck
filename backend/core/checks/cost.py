from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Any

from core.checks.util import fnum, param
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Result, Rule, fail, unable
from core.extract.facts import Fact


def _rs(x: float) -> str:
    return f"{x:,.2f}"


@check("boq_arithmetic")
def boq_arithmetic(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    """Item amount = qty x rate; bill total = sum of item amounts; abstract = bill totals; civil = sum."""
    m = ctx.model
    items = m.entity_ids("boq_item")
    if not items:
        yield unable("no BOQ items were found (BOQ workbook not uploaded?)")
        return
    tol = rule.params.get("tolerance_rs", 1.0)

    def off(a: float, b: float) -> bool:
        return bool(abs(a - b) > max(tol, 1e-6 * abs(b)))

    bill_sum: dict[str, float] = defaultdict(float)
    for iid in items:
        it = m.entity("boq_item", iid)
        q, r, a = fnum(it.get("qty")), fnum(it.get("rate_rs")), fnum(it.get("amount_rs"))
        if a is not None and "bill" in it:
            bill_sum[str(it["bill"].value)] += a
        if q is None or r is None or a is None:
            continue
        if off(a, q * r):
            yield fail(
                [it["amount_rs"], it["qty"], it["rate_rs"]],
                key=f"item:{iid}",
                what=f"Amount of item {iid}",
                stated=_rs(a),
                computed_value=_rs(q * r),
                diff=_rs(a - q * r),
            )
    totals = m.keyed("boq.bill_total_rs")
    for bill, f in totals.items():
        s, v = bill_sum.get(bill), fnum(f)
        if s is not None and v is not None and off(v, s):
            yield fail(
                [f],
                key=f"bill:{bill}",
                what=f"Total of Bill {bill}",
                stated=_rs(v),
                computed_value=_rs(s),
                diff=_rs(v - s),
            )
    for bill, f in m.keyed("boq.abstract_bill_total_rs").items():
        t, v = totals.get(bill), fnum(f)
        if t is not None and v is not None and off(v, float(t.value)):
            yield fail(
                [f, t],
                key=f"abstract:{bill}",
                what=f"Abstract amount for Bill {bill}",
                stated=_rs(v),
                computed_value=_rs(float(t.value)),
                diff=_rs(v - float(t.value)),
            )
    civil = m.canonical("boq.civil_total_rs")
    civil_v = fnum(civil)
    if civil_v is not None and totals:
        s = sum(float(f.value) for f in totals.values())
        if off(civil_v, s):
            yield fail(
                [civil],
                key="civil",
                what="Total civil cost in the abstract",
                stated=_rs(civil_v),
                computed_value=_rs(s),
                diff=_rs(civil_v - s),
            )


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z]+", s.lower()) if len(t) > 2}


@check("rate_vs_sor")
def rate_vs_sor(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    sor = param(ctx, "sor", default={})
    if not sor:
        yield unable("no Schedule of Rates is loaded in the knowledge base")
        return
    threshold = param(ctx, "cost", "rate_deviation_pct", default=15)
    sor_tokens = {k: _tokens(v.get("desc", "")) for k, v in sor.items()}
    for iid in m.entity_ids("boq_item"):
        it = m.entity("boq_item", iid)
        rate = fnum(it.get("rate_rs"))
        if rate is None:
            continue
        ref = sor.get(iid)
        if ref is None and "description" in it:  # fall back to description similarity
            toks = _tokens(str(it["description"].value))
            best = max(
                sor_tokens,
                key=lambda k: len(toks & sor_tokens[k]) / max(1, len(toks | sor_tokens[k])),
                default=None,
            )
            if best and len(toks & sor_tokens[best]) / max(1, len(toks | sor_tokens[best])) >= 0.6:
                ref = sor[best]
        if not ref:
            continue
        dev = (rate - ref["rate"]) / ref["rate"] * 100
        if abs(dev) > threshold:
            yield fail(
                [it["rate_rs"]],
                key=iid,
                computed={"sor_rate": ref["rate"], "deviation_pct": round(dev, 1)},
                item=iid,
                desc=str(it["description"].value if "description" in it else "")[:60],
                rate=f"{rate:,.0f}",
                sor=f"{ref['rate']:,.0f}",
                dev=dev,
            )


def _lane_config(text: str) -> str | None:
    t = text.lower()
    for n, word in (("6", "six"), ("4", "four"), ("2", "two")):
        if f"{n}-lane" in t or f"{n} lane" in t or f"{word}-lan" in t or f"{word} lan" in t:
            return f"{n}-lane"
    return None


def cost_benchmark(ctx: ReviewContext) -> dict[str, Any] | None:
    """Civil cost per km vs the KB band for the lane configuration and predominant terrain.
    None when civil cost, length or lane configuration is unknown. Shared by COST-03 and the overview."""
    m = ctx.model
    civil_f = m.canonical("cost.civil_cr")
    civil = fnum(civil_f)
    if civil is None and (b := m.canonical("boq.civil_total_rs")) is not None:
        civil_f, civil = b, float(b.value) / 1e7
    length = fnum(m.canonical("project.length_km")) or fnum(m.canonical("boq.project_length_km"))
    config = _lane_config(str(m.value("project.lane_config", default="")))
    if civil is None or not length or config is None:
        return None
    by_terrain: dict[str, float] = defaultdict(float)
    for sid in m.entity_ids("segment"):
        s = m.entity("segment", sid)
        a, b_ = fnum(s.get("from_km")), fnum(s.get("to_km"))
        if "terrain" in s and a is not None and b_ is not None:
            by_terrain[str(s["terrain"].value).lower()] += b_ - a
    terrain = max(by_terrain, key=lambda k: by_terrain[k]) if by_terrain else "plain"
    band = param(ctx, "cost", "civil_cost_cr_per_km", config, terrain)
    per_km = civil / length
    return {
        "civil_cr": round(civil, 2),
        "length_km": length,
        "per_km_cr": round(per_km, 2),
        "config": config,
        "terrain": terrain,
        "band": list(band) if band else None,
        "within": bool(band) and band[0] <= per_km <= band[1],
        "fact": civil_f,
        "source": param(ctx, "cost", "source", default="unknown"),
    }


@check("cost_per_km")
def cost_per_km(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    b = cost_benchmark(ctx)
    if b is None:
        yield unable("civil cost, project length or lane configuration not found")
        return
    if not b["band"] or b["within"]:
        return
    lo, hi = b["band"]
    yield fail(
        [b["fact"]],
        key="per_km",
        computed={"per_km_cr": b["per_km_cr"]},
        per_km=f"{b['per_km_cr']:.2f}",
        config=b["config"],
        terrain=b["terrain"],
        lo=lo,
        hi=hi,
    )


@check("percent_heads")
def percent_heads(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    limits = param(ctx, "cost", "percent_heads_max", default={})
    for hid in m.entity_ids("cost_head"):
        h = m.canonical("cost_head.head", hid)
        if h is None:
            continue
        text = str(h.value)
        mm = re.search(r"@\s*(\d+(?:\.\d+)?)\s*%", text)
        if not mm:
            continue
        pct = float(mm.group(1))
        for key, limit in limits.items():
            if key in text.lower() and pct > limit + 1e-9:
                yield fail([h], key=hid, head=text, pct=f"{pct:g}", limit=limit)


@check("boq_duplicates")
def boq_duplicates(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    seen: dict[tuple[str, str], tuple[str, Fact]] = {}
    for iid in m.entity_ids("boq_item"):
        it = m.entity("boq_item", iid)
        if "description" not in it:
            continue
        k = (
            " ".join(str(it["description"].value).lower().split()),
            str(it["unit"].value).lower() if "unit" in it else "",
        )
        if k in seen:
            other, f = seen[k]
            yield fail([f, it["description"]], key=f"{other}:{iid}", a=other, b=iid, desc=k[0][:60])
        else:
            seen[k] = (iid, it["description"])


@check("boq_units")
def boq_units(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    families = param(ctx, "cost", "unit_families", default={})
    for iid in m.entity_ids("boq_item"):
        it = m.entity("boq_item", iid)
        if "description" not in it or "unit" not in it:
            continue
        desc, unit = str(it["description"].value).lower(), str(it["unit"].value).lower().strip(". ")
        for pattern, allowed in families.items():
            if re.search(pattern, desc):
                if unit not in [a.lower() for a in allowed]:
                    yield fail(
                        [it["unit"]],
                        key=iid,
                        item=iid,
                        desc=desc[:60],
                        unit=unit,
                        expected=", ".join(allowed),
                    )
                break
