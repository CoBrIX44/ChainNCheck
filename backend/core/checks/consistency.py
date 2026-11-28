"""Cross-document consistency. Disagreements are reported with ALL sources as evidence; the checks do
not decide which source is right — that is the reviewer's call."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator

from core.checks.util import (
    TYPE_LABEL,
    describe_groups,
    facts_of,
    fnum,
    group_values,
    km,
    struct_type,
    where,
)
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Evidence, Result, Rule, Severity, fail
from core.extract.facts import Fact

Item = tuple[float, list[Fact], str]


def _items(facts: list[Fact], label_fn=where) -> list[Item]:  # type: ignore[no-untyped-def]
    return [(v, [f], label_fn(f)) for f in facts if (v := fnum(f)) is not None]


@check("consistent_project_length")
def consistent_project_length(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    items = _items(m.all("project.length_km") + m.all("boq.project_length_km"))
    s, e = m.canonical("project.start_km"), m.canonical("project.end_km")
    if fnum(s) is not None and fnum(e) is not None:
        items.append((round(fnum(e) - fnum(s), 3), [s, e], f"end - start chainage, {where(s)}"))  # type: ignore[operator,list-item,arg-type]
    groups = group_values(items, rule.params.get("tolerance_km", 0.05))
    if len(groups) > 1:
        yield fail(facts_of(groups), key="length", values=describe_groups(groups, "{:g}", " km"))


def _extreme(m, entity_type: str, field: str, pick) -> Fact | None:  # type: ignore[no-untyped-def]
    vals = [
        f for e in m.entity_ids(entity_type) if (f := m.canonical(f"{entity_type}.{field}", e)) is not None
    ]
    return pick(vals, key=lambda f: float(f.value)) if vals else None


@check("consistent_terminal_chainages")
def consistent_terminal_chainages(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_km", 0.005)
    for which, key, field, pick, label in (
        ("Start", "project.start_km", "from_km", min, "first"),
        ("End", "project.end_km", "to_km", max, "last"),
    ):
        items = _items(m.all(key))
        for et, name in (
            ("segment", "homogeneous sections"),
            ("grade", "vertical profile"),
            ("pp_sheet", "plan & profile drawings"),
        ):
            f = _extreme(m, et, field, pick)
            if f is not None:
                items.append((float(f.value), [f], f"{label} of {name}, {where(f)}"))
        groups = group_values(items, tol)
        if len(groups) > 1:
            yield fail(facts_of(groups), key=which, which=which, values=describe_groups(groups, km))


@check("chainage_continuity")
def chainage_continuity(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_km", 0.002)
    for et, table in (
        ("segment", "homogeneous sections table"),
        ("grade", "vertical profile table"),
        ("pp_sheet", "plan & profile drawings"),
    ):
        rows = []
        for e in m.entity_ids(et):
            a, b = m.canonical(f"{et}.from_km", e), m.canonical(f"{et}.to_km", e)
            if a is not None and b is not None:
                rows.append((float(a.value), float(b.value), e, a, b))
        rows.sort()
        for (_a0, b0, e0, _fa0, fb0), (a1, _b1, e1, fa1, _fb1) in zip(rows, rows[1:], strict=False):
            if a1 > b0 + tol:
                yield fail(
                    [fb0, fa1],
                    key=f"{et}:{e0}:{e1}",
                    chainage=(b0, a1),
                    kind="gap",
                    a=e0,
                    b=e1,
                    table=table,
                    from_=km(b0),
                    to=km(a1),
                )
            elif a1 < b0 - tol:
                yield fail(
                    [fb0, fa1],
                    key=f"{et}:{e0}:{e1}",
                    chainage=(a1, b0),
                    kind="overlap",
                    a=e0,
                    b=e1,
                    table=table,
                    from_=km(a1),
                    to=km(b0),
                )


@check("structure_counts")
def structure_counts(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    listed: dict[str, list[Fact]] = defaultdict(list)
    for sid in m.entity_ids("structure"):
        t = m.canonical("structure.type", sid)
        if t is not None and (st := struct_type(t.value)):
            listed[st].append(m.canonical("structure.chainage", sid) or t)
    gads: dict[str, list[Fact]] = defaultdict(list)
    unidentified = 0
    for g in m.entity_ids("gad"):
        t = m.canonical("gad.type", g)
        if t is not None and (st := struct_type(t.value)):
            gads[st].append(t)
        elif g.startswith("GAD-p"):
            unidentified += 1
    summary: dict[str, list[Fact]] = defaultdict(list)
    for (key, ent), _ in m._by_key.items():
        if key.startswith("structures.count.") and ent is None:
            summary[key.rsplit(".", 1)[1]].extend(m.all(key))
    for st in sorted(set(listed) | set(summary) | set(gads)):
        n_list = len(listed.get(st, []))
        items: list[Item] = []
        if n_list:
            first, last = listed[st][0], listed[st][-1]
            items.append(
                (n_list, [first] + ([last] if last is not first else []), f"structures list, {where(first)}")
            )
        for f in summary.get(st, []):
            if (v := fnum(f)) is not None:
                items.append((v, [f], f"summary, {where(f)}"))
        if gads:  # only compare drawings if the drawing volume was submitted
            n_gad = len(gads.get(st, []))
            ev = gads[st][:1] if gads.get(st) else []
            items.append((n_gad, ev, "GADs in drawing volume"))
        groups = group_values(items, 0)
        if len(groups) <= 1:
            continue
        severity: Severity | None = None
        if gads and unidentified:
            non_gad = [g for g in groups if any("GADs" not in lab for _, _, lab in g)]
            gap = abs(max(v for v, _, _ in items) - min(v for v, _, _ in items))
            if len(non_gad) == 1 and gap <= unidentified:
                severity = "minor"  # explained by drawings whose title block could not be read
        values = "; ".join(f"{int(v)} ({lab})" for g in groups for v, _, lab in g)
        yield fail(facts_of(groups), key=st, severity=severity, type=TYPE_LABEL.get(st, st), values=values)


@check("structure_chainages")
def structure_chainages(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_km", 0.02)
    for sid in m.entity_ids("structure"):
        lst = m.canonical("structure.chainage", sid)
        if lst is None:
            continue
        a = float(lst.value)
        for key, label in (
            ("gad.chainage", "GAD title block"),
            ("pp_mark.chainage", "plan & profile drawing"),
        ):
            other = m.canonical(key, sid)
            if other is None:
                continue
            b = float(other.value)
            if abs(a - b) > tol:
                yield fail(
                    [lst, other],
                    key=f"{sid}:{key}",
                    chainage=(min(a, b), max(a, b)),
                    id=sid,
                    a=km(a),
                    b=km(b),
                    where=label,
                )


DIMS = [
    ("carriageway_w", "Carriageway width (per direction)"),
    ("paved_shoulder_w", "Paved shoulder width"),
    ("earthen_shoulder_w", "Earthen shoulder width"),
    ("median_w", "Median width"),
    ("row_w", "Right of way"),
]


@check("cross_section_consistency")
def cross_section_consistency(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_m", 0.01)
    for field, label in DIMS:
        d = m.canonical(f"design.{field}")
        if fnum(d) is None:
            continue
        for t in m.entity_ids("tcs"):
            x = m.canonical(f"tcs.{field}", t)
            if fnum(x) is None or abs(fnum(x) - fnum(d)) <= tol:  # type: ignore[operator]
                continue
            fr, to = m.canonical("tcs.from_km", t), m.canonical("tcs.to_km", t)
            rng = f"{km(fnum(fr))} to {km(fnum(to))}" if fr and to else "range not stated"
            yield fail(
                [d, x],
                key=f"{field}:{t}",
                chainage=(fnum(fr), fnum(to)),
                dim=label,
                a=fnum(d),
                b=fnum(x),
                tcs=t,
                range=rng,
            )


@check("consistent_cost")
def consistent_cost(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_cr", 0.05)
    tpc = _items(m.all("project.tpc_cr") + m.all("cost.tpc_cr") + m.all("economics.tpc_cr"))
    groups = group_values(tpc, tol)
    if len(groups) > 1:
        yield fail(
            facts_of(groups),
            key="tpc",
            what="Total Project Cost (Rs crore)",
            values=describe_groups(groups, "{:,.2f}"),
        )
    civil = _items(m.all("cost.civil_cr"))
    civil += [(v / 1e7, [f], where(f)) for f in m.all("boq.civil_total_rs") if (v := fnum(f)) is not None]
    groups = group_values(civil, tol)
    if len(groups) > 1:
        yield fail(
            facts_of(groups),
            key="civil",
            what="Civil cost (Rs crore) in the estimate vs the BOQ",
            values=describe_groups(groups, "{:,.2f}"),
        )


PAIRS = [
    ("pavement.cvpd", "traffic.cvpd", "Commercial vehicles per day (design)"),
    ("pavement.growth_rate_pct", "traffic.growth_rate_pct", "Traffic growth rate (%)"),
    ("pavement.vdf", "traffic.vdf_adopted", "Vehicle damage factor"),
]


@check("traffic_pavement_inputs")
def traffic_pavement_inputs(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    tol = rule.params.get("tolerance_pct", 1.0) / 100
    for pk, tk, label in PAIRS:
        p, t = m.canonical(pk), m.canonical(tk)
        if fnum(p) is None or fnum(t) is None:
            continue
        a, b = fnum(p), fnum(t)
        if a is None or b is None:
            continue
        if abs(a - b) > tol * max(abs(b), 1e-9):
            yield fail([p, t], key=pk, what=label, a=f"{a:g}", b=f"{b:g}")


@check("project_identity")
def project_identity(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    mentions = ctx.model.all("mention.project_nh")
    if not mentions:
        return
    counts = Counter(str(f.value) for f in mentions)
    project, n = counts.most_common(1)[0]
    if n < 2:
        return
    seen: set[tuple[str, int | None, str]] = set()
    for f in mentions:
        if str(f.value) == project or (f.doc, f.page, str(f.value)) in seen:
            continue
        seen.add((f.doc, f.page, str(f.value)))
        canonical = next(x for x in mentions if str(x.value) == project)
        yield fail(
            [Evidence.of(f), Evidence.of(canonical, role="reference")],
            key=f"{f.doc}:{f.page}:{f.value}",
            other=f.quote or f.value,
            project=canonical.quote or project,
            where=where(f),
        )


@check("junctions_present_if_listed")
def junctions_present_if_listed(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    if "junctions" in ctx.sections() and not ctx.model.entity_ids("junction"):
        p = ctx.sections()["junctions"][0]
        yield fail([Evidence(p.doc, p.page, role="context")], key="junctions")
