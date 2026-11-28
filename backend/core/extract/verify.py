"""Fact verification: provenance and plausibility. Adjusts confidence and sets flags; never drops."""

from __future__ import annotations

import re

from core.extract.facts import Fact
from core.extract.values import km
from core.ingest.types import DocumentData

# key suffix → plausible range. Deliberately wide: out-of-range ≠ wrong, it lowers confidence.
RANGES: list[tuple[str, float, float]] = [
    ("length_km", 0.05, 2500),
    ("radius_m", 5, 50000),
    ("gradient_pct", -15, 15),
    ("design_speed", 10, 150),
    ("cbr", 0.5, 100),
    ("vertical_clearance_m", 1, 40),
    ("superelevation", 0, 0.2),
    ("_w", 0.1, 200),
    ("design_msa", 0.1, 2000),
    ("ldf", 0.1, 1),
    ("vdf", 0.1, 15),
    ("growth_rate_pct", 0, 25),
    ("eirr_pct", -50, 100),
    ("tpc_cr", 0.1, 1e6),
    ("design_life_yr", 1, 100),
    ("_km", 0, 5000),
]
_NUMS = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")
_CHAINAGES = re.compile(r"(?:km\.?\s*)?\d{1,4}\s*\+\s*\d{1,3}", re.I)


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def _value_in_quote(value: float, quote: str) -> bool:
    for m in _NUMS.finditer(quote):
        try:
            if abs(float(m.group(0).replace(",", "")) - value) <= 1e-6 * max(1.0, abs(value)):
                return True
        except ValueError:
            continue
    for m in _CHAINAGES.finditer(quote):
        try:
            if abs(km(m.group(0)) - value) < 1e-6:
                return True
        except ValueError:
            continue
    return False


def verify(facts: list[Fact], docs: dict[str, DocumentData]) -> list[Fact]:
    page_text: dict[tuple[str, int], str] = {}
    for d in docs.values():
        for p in d.pages:
            page_text[(d.filename, p.page_no)] = _norm(p.text)
    for f in facts:
        if f.page is not None and f.quote:
            text = page_text.get((f.doc, f.page), "")
            if _norm(f.quote) not in text:
                f.flags.append("quote_not_on_page")
                f.confidence *= 0.5
        if f.page is None and f.cell is None:
            f.flags.append("no_provenance")
            f.confidence *= 0.3
        if isinstance(f.value, int | float) and not isinstance(f.value, bool):
            v = float(f.value)
            if f.quote and f.extractor not in {"boq_xlsx"} and not _value_in_quote(v, f.quote):
                f.flags.append("value_not_in_quote")
                f.confidence *= 0.6
            for suffix, lo, hi in RANGES:
                if f.key.endswith(suffix):
                    if not lo <= v <= hi:
                        f.flags.append("out_of_range")
                        f.confidence *= 0.5
                    break
        f.confidence = round(min(f.confidence, 1.0), 3)
    return facts
