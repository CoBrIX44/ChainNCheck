"""Helpers shared by checks."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from core.engine.context import ReviewContext
from core.engine.types import Evidence
from core.extract.facts import Fact

STRUCT_TYPES: list[tuple[str, str]] = [
    ("major_bridge", r"major\s*bridge|\bmjb\b"),
    ("minor_bridge", r"minor\s*bridge|\bmnb\b"),
    ("box_culvert", r"culvert"),
    ("vup", r"vehicular\s*under\s*pass|\bvup\b"),
    ("lvup", r"light\s*vehicular|\blvup\b"),
    ("pup", r"pedestrian\s*under\s*pass|\bpup\b"),
    ("rob", r"road\s*over\s*bridge|\brob\b"),
    ("rub", r"road\s*under\s*bridge|\brub\b"),
    ("flyover", r"flyover|fly-over"),
]
TYPE_LABEL = {
    "major_bridge": "major bridges",
    "minor_bridge": "minor bridges",
    "box_culvert": "culverts",
    "vup": "vehicular underpasses",
    "lvup": "light vehicular underpasses",
    "pup": "pedestrian underpasses",
    "rob": "road over bridges",
    "rub": "road under bridges",
    "flyover": "flyovers",
}


def struct_type(text: Any) -> str | None:
    t = str(text).lower()
    for canon, pat in STRUCT_TYPES:
        if re.search(pat, t):
            return canon
    return None


def km(x: float | None) -> str:
    if x is None:
        return "?"
    m = round(float(x) * 1000)
    return f"km {m // 1000}+{m % 1000:03d}"


def where(f: Fact | Evidence) -> str:
    doc = f.doc or "?"
    if f.cell:
        return f"{doc} {f.cell}"
    return f"{doc} p.{f.page}" if f.page else doc


def fnum(f: Fact | None) -> float | None:
    if f is None or isinstance(f.value, bool):
        return None
    if isinstance(f.value, int | float):
        return float(f.value)
    return None


def group_values(
    facts: Iterable[tuple[float, list[Fact], str]], tol: float
) -> list[list[tuple[float, list[Fact], str]]]:
    """Group (value, facts, label) items whose values are within `tol` of the group's first value."""
    groups: list[list[tuple[float, list[Fact], str]]] = []
    for item in sorted(facts, key=lambda x: x[0]):
        for g in groups:
            if abs(g[0][0] - item[0]) <= tol:
                g.append(item)
                break
        else:
            groups.append([item])
    return groups


def describe_groups(
    groups: list[list[tuple[float, list[Fact], str]]], fmt: str | Any = "{:g}", unit: str = ""
) -> str:
    """'49.6 km (vol1 p.3); 48.6 km (boq.xlsx Abstract!B2, ...)'. `fmt` is a format string or a callable."""
    parts = []
    for g in groups:
        sources = ", ".join(dict.fromkeys(label for _, _, label in g))
        shown = fmt(g[0][0]) if callable(fmt) else fmt.format(g[0][0])
        parts.append(f"{shown}{unit} ({sources})")
    return "; ".join(parts)


def facts_of(groups: list[list[tuple[float, list[Fact], str]]]) -> list[Fact]:
    out: list[Fact] = []
    for g in groups:
        for _, fs, _ in g:
            out.extend(fs)
    return out


def doc_evidence(ctx: ReviewContext, section: str | None = None) -> list[Evidence]:
    """Context evidence for 'missing' findings: first page of a related section, else the main volume."""
    if section and section in ctx.sections():
        p = ctx.sections()[section][0]
        return [Evidence(p.doc, p.page, role="context")]
    doc = ctx.main_doc()
    return [Evidence(doc, None, role="context")] if doc else []


def segment_at(ctx: ReviewContext, chainage: float) -> dict[str, Fact]:
    for it in ctx.model.at(chainage, "segment"):
        return ctx.model.entity("segment", it.entity)
    return {}


def terrain_at(ctx: ReviewContext, chainage: float, own: Fact | None = None) -> str | None:
    if own is not None:
        return str(own.value).lower()
    seg = segment_at(ctx, chainage)
    return str(seg["terrain"].value).lower() if "terrain" in seg else None


def param(ctx: ReviewContext, *path: str, default: Any = None) -> Any:
    cur: Any = ctx.kb
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur
