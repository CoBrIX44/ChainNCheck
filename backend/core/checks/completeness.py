from __future__ import annotations

import re
from collections.abc import Iterator

from core.checks.util import doc_evidence, km, param, struct_type, where
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Evidence, Result, Rule, fail, unable


def _pdf_pages(ctx: ReviewContext) -> bool:
    return bool(ctx.pages)


@check("required_sections")
def required_sections(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    if not _pdf_pages(ctx):
        yield unable("no report pages were processed")
        return
    present = ctx.sections()
    for sec, label in param(ctx, "checklist", "dpr", "required_sections", default={}).items():
        if sec not in present:
            yield fail(doc_evidence(ctx, "contents"), key=sec, label=label)


@check("required_annexures")
def required_annexures(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    if not _pdf_pages(ctx):
        yield unable("no report pages were processed")
        return
    present = ctx.sections()
    for sec, label in param(ctx, "checklist", "dpr", "required_annexures", default={}).items():
        if sec not in present:
            yield fail(doc_evidence(ctx, "contents"), key=sec, label=label)


@check("required_drawings")
def required_drawings(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    present = ctx.sections()
    if not _pdf_pages(ctx):
        yield unable("no report pages were processed")
        return
    # plan & profile coverage
    sheets = []
    for e in m.entity_ids("pp_sheet"):
        s = m.entity("pp_sheet", e)
        if "from_km" in s and "to_km" in s:
            sheets.append((float(s["from_km"].value), float(s["to_km"].value), s["from_km"]))
    start, end = m.value("project.start_km"), m.value("project.end_km")
    if not sheets and "drawing_plan_profile" not in present:
        yield fail(doc_evidence(ctx), key="pp", what="No plan & profile drawings were found.")
    elif sheets and isinstance(start, float | int) and isinstance(end, float | int):
        sheets.sort()
        cursor = float(start)
        for a, b, f in sheets:
            if a > cursor + 0.1:
                yield fail(
                    [f],
                    key=f"pp-gap-{cursor:.3f}",
                    chainage=(cursor, a),
                    what=f"Plan & profile drawings do not cover {km(cursor)} to {km(a)}.",
                )
            cursor = max(cursor, b)
        if cursor < float(end) - 0.1:
            yield fail(
                [sheets[-1][2]],
                key=f"pp-gap-{cursor:.3f}",
                chainage=(cursor, float(end)),
                what=f"Plan & profile drawings do not cover {km(cursor)} to {km(end)}.",
            )
    # typical cross sections
    if not m.entity_ids("tcs") and "drawing_tcs" not in present:
        yield fail(doc_evidence(ctx), key="tcs", what="No typical cross-section drawings were found.")
    # a GAD for every listed structure that needs one
    needs = set(param(ctx, "checklist", "dpr", "gad_required_for", default=[]))
    gads = set(m.entity_ids("gad"))
    unidentified = []
    for g in gads:
        if g.startswith("GAD-p"):
            c = m.canonical("gad.chainage", g)
            if c is not None:
                unidentified.append(float(c.value))
    for sid in m.entity_ids("structure"):
        s = m.entity("structure", sid)
        stype = struct_type(s["type"].value) if "type" in s else None
        if stype not in needs or sid in gads:
            continue
        ch = s.get("chainage")
        if ch is not None and any(abs(u - float(ch.value)) < 0.03 for u in unidentified):
            continue  # a GAD with an unreadable title exists at this chainage
        chv = float(ch.value) if ch is not None else None
        yield fail(
            [ch or s["type"]],
            key=f"gad-{sid}",
            chainage=(chv, chv),
            what=f"No general arrangement drawing (GAD) was found for {sid} ({s['type'].value}) "
            f"at {km(chv)}.",
        )


@check("required_clearances")
def required_clearances(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    m = ctx.model
    types = [
        str(m.entity("clearance", e).get("type").value).lower()  # type: ignore[union-attr]
        for e in m.entity_ids("clearance")
        if "type" in m.entity("clearance", e)
    ]
    wanted: dict[str, str] = dict(param(ctx, "checklist", "dpr", "required_clearances", default={}))
    has_rail = any(
        struct_type(m.entity("structure", s)["type"].value if "type" in m.entity("structure", s) else "")
        in set(param(ctx, "checklist", "dpr", "railway_clearance_if", default=[]))
        for s in m.entity_ids("structure")
    )
    if has_rail:
        wanted["railway"] = param(ctx, "checklist", "dpr", "railway_clearance", default="railway")
    for label, pattern in wanted.items():
        if not any(re.search(pattern, t) for t in types):
            yield fail(doc_evidence(ctx, "environment"), key=label, label=label)


@check("land_schedules_present")
def land_schedules_present(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    if not ctx.model.entity_ids("land"):
        yield fail(doc_evidence(ctx, "land_acquisition"), key="land")


@check("road_safety_present")
def road_safety_present(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    sec = param(ctx, "checklist", "dpr", "road_safety_section", default="road_safety")
    if _pdf_pages(ctx) and sec not in ctx.sections():
        yield fail(doc_evidence(ctx, "contents"), key="rsa")


@check("placeholders")
def placeholders(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    seen: set[tuple[str, int | None, str]] = set()
    for f in ctx.model.all("mention.placeholder"):
        k = (f.doc, f.page, str(f.value).upper())
        if k in seen:
            continue
        seen.add(k)
        yield fail([Evidence.of(f)], key="|".join(map(str, k)), token=f.value, where=where(f))
