"""Regex extractors for facts stated in running text, plus document-wide 'mentions'."""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.extract.facts import Fact
from core.extract.values import num
from core.ingest.types import DocumentData, PageData

_N = r"(\d[\d,]*(?:\.\d+)?)"


@dataclass
class Pattern:
    key: str
    regex: re.Pattern[str]
    sections: set[str] | None = None
    parser: str = "num"
    unit: str | None = None
    key_by_section: dict[str, str] | None = None  # override key depending on section

    def key_for(self, section: str | None) -> str:
        if self.key_by_section and section in self.key_by_section:
            return self.key_by_section[section]
        return self.key


def P(
    key: str,
    rx: str,
    sections: set[str] | None = None,
    parser: str = "num",
    unit: str | None = None,
    key_by_section: dict[str, str] | None = None,
) -> Pattern:
    return Pattern(key, re.compile(rx, re.I | re.S), sections, parser, unit, key_by_section)


PROSE: list[Pattern] = [
    P("project.length_km", rf"total length of\s*(?:about\s*|approx(?:imately)?\.?\s*)?{_N}\s*km", unit="km"),
    P(
        "project.tpc_cr",
        rf"total project cost(?:\s*\(tpc\))?\s*(?:of|is|works out to)?\s*(?:rs\.?|inr)\s*{_N}\s*crore",
        unit="Rs crore",
        key_by_section={"economics": "economics.tpc_cr", "cost_estimate": "cost.tpc_cr"},
    ),
    P("traffic.cvpd", rf"{_N}\s*cvpd", {"traffic"}),
    P("traffic.growth_rate_pct", rf"growth rate of\s*{_N}\s*%", {"traffic"}, unit="%"),
    P("traffic.base_year", r"base year (?:is\s*|of\s*)?(\d{4})", {"traffic"}, parser="int"),
    P("traffic.opening_year", r"opening year\s*(?:of\s*|is\s*)?(\d{4})", {"traffic"}, parser="int"),
    P("traffic.vdf_adopted", rf"vdf adopted[^.\d]*{_N}", {"annex_axle_load", "traffic"}),
    P(
        "pavement.code_ref",
        r"designed (?:as per|in accordance with)\s*(IRC\s*:\s*\d+\s*-\s*\d{4})",
        {"pavement"},
        parser="text",
    ),
    P(
        "pavement.design_life_yr",
        r"design life of\s*(\d{1,3})\s*years",
        {"pavement"},
        parser="int",
        unit="years",
    ),
    P(
        "soil.avg_cbr",
        rf"average (?:soaked )?cbr[^.%]*?{_N}\s*%",
        {"surveys", "pavement", "annex_soil"},
        unit="%",
    ),
    P("env.trees_to_cut", rf"{_N}\s+trees\b", {"environment", "executive_summary"}, parser="int"),
    P(
        "economics.eirr_pct",
        rf"eirr\s+(?:works out to|is|of)\s*{_N}\s*%",
        {"economics", "executive_summary"},
        unit="%",
    ),
    P("economics.firr_pct", rf"firr\s+(?:works out to|is|of)?\s*(?:to\s*)?{_N}\s*%", {"economics"}, unit="%"),
    P(
        "cost.civil_per_km_cr",
        rf"rs\.?\s*{_N}\s*crore per km",
        {"cost_estimate", "economics"},
        unit="Rs crore/km",
    ),
]

MENTIONS: list[Pattern] = [
    # the NH a "<place> - <place> section of NH-xx" phrase names: identifies the project, unlike any
    # NH that is merely crossed or connected
    P(
        "mention.project_nh",
        r"(?:[A-Z][\w.]*(?:\s*-\s*[A-Z][\w.]*)?\s+)?section\s+of\s+(NH[- ]?\d{1,4}[A-Z]{0,2})\b",
        parser="text",
    ),
    P("mention.nh_number", r"\b(NH[- ]?\d{1,4}[A-Z]{0,2})\b", parser="text"),
    P("mention.code_ref", r"\b(IRC\s*:\s*(?:SP\s*:\s*)?\d{1,3}\s*-\s*\d{4})\b", parser="text"),
    P("mention.placeholder", r"\b(TBD|TBA|XX+|lorem ipsum|\?{3,})\b", parser="text"),
]


def _norm_text_value(v: str) -> str:
    return re.sub(r"\s+", "", v.upper().replace(" ", "")) if v.upper().startswith(("NH", "IRC")) else v


def _scan(page: PageData, doc: str, patterns: list[Pattern], extractor: str) -> list[Fact]:
    out: list[Fact] = []
    text = page.text
    for pat in patterns:
        if pat.sections and page.section not in pat.sections:
            continue
        for m in pat.regex.finditer(text):
            raw = m.group(1)
            try:
                if pat.parser == "num":
                    val: float | int | str = num(raw)
                elif pat.parser == "int":
                    val = int(num(raw))
                else:
                    val = _norm_text_value(" ".join(raw.split()))
            except ValueError:
                continue
            quote = " ".join(m.group(0).split())
            out.append(
                Fact(
                    key=pat.key_for(page.section),
                    value=val,
                    doc=doc,
                    page=page.page_no,
                    bbox=page.find_bbox(raw.split()[0]) or page.find_bbox(raw),
                    quote=quote,
                    unit=pat.unit,
                    section=page.section,
                    extractor=extractor,
                    confidence=0.8 if not page.is_ocr else 0.7 * (page.ocr_conf or 1.0),
                )
            )
    return out


def extract_prose(doc: DocumentData) -> list[Fact]:
    facts: list[Fact] = []
    for page in doc.pages:
        if page.section and page.section.startswith("drawing_"):
            continue
        facts += _scan(page, doc.filename, PROSE, "prose_regex")
    return facts


def extract_mentions(doc: DocumentData) -> list[Fact]:
    facts: list[Fact] = []
    for page in doc.pages:
        facts += _scan(page, doc.filename, MENTIONS, "mention")
    return facts
