"""Page → DPR section classification.

1. Strip running headers/footers (lines repeated on > 40 % of a document's pages).
2. Drawings: recognised anywhere on the page by title-block phrases.
3. Chapter headings: numbered/known heading lines near the top of the page change the section;
   pages without a heading inherit the previous page's section (lower confidence).
4. Pages still unresolved go to the LLM classifier when one is available.
"""

from __future__ import annotations

import re
from collections import Counter

from core.ingest.types import DocumentData, PageData
from core.llm import LLMClient, LLMUnavailable, load_prompt

SECTIONS = [
    "cover",
    "contents",
    "executive_summary",
    "introduction",
    "existing_conditions",
    "surveys",
    "traffic",
    "design_standards",
    "geometric_design",
    "pavement",
    "structures",
    "junctions",
    "road_safety",
    "environment",
    "land_acquisition",
    "cost_estimate",
    "economics",
    "conclusions",
    "annex_traffic_counts",
    "annex_axle_load",
    "annex_soil",
    "annex_other",
    "drawing_plan_profile",
    "drawing_tcs",
    "drawing_gad",
    "drawing_other",
    "boq",
    "unknown",
]

# (section, pattern) — order matters: first match wins. Matched against a heading line.
_HEADING_RULES: list[tuple[str, re.Pattern[str]]] = [
    (s, re.compile(p, re.I))
    for s, p in [
        ("contents", r"^(table of )?contents$"),
        ("executive_summary", r"executive summary"),
        ("annex_traffic_counts", r"annex(ure)?.*(traffic|volume count|count sheet)"),
        ("annex_axle_load", r"annex(ure)?.*axle"),
        ("annex_soil", r"annex(ure)?.*(soil|subgrade|material)"),
        ("annex_other", r"^annex(ure)?\b"),
        ("introduction", r"introduction"),
        (
            "existing_conditions",
            r"existing (road|condition|features)|project road and existing|road inventory",
        ),
        ("surveys", r"surveys? and investigations?|investigations?$"),
        ("traffic", r"traffic (surveys?|studies|analysis)|traffic and"),
        ("design_standards", r"design (standards|criteria)"),
        ("geometric_design", r"geometric design|alignment and"),
        ("pavement", r"pavement design|pavement"),
        ("structures", r"^(\d+\s+)?(structures|bridges and structures|bridges)"),
        ("junctions", r"junctions?|intersections?"),
        ("road_safety", r"road safety"),
        ("environment", r"environment|forest|social"),
        ("land_acquisition", r"land acquisition|land plan"),
        ("cost_estimate", r"cost estimate|abstract of cost|project cost"),
        ("economics", r"economic|financial analysis"),
        ("conclusions", r"conclusions?|recommendations?"),
    ]
]
# Title-block lines: the phrase must make up (almost) the whole line, so prose such as
# "general arrangement drawings are in Volume III" does not turn a report page into a drawing.
_DRAWING_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "drawing_plan_profile",
        re.compile(r"^\s*(drawing\s*:?\s*)?plan\s*(and|&)\s*(longitudinal\s*)?profile\b.{0,30}$", re.I),
    ),
    ("drawing_tcs", re.compile(r"^\s*typical cross[- ]?sections?\b.{0,70}$", re.I)),
    (
        "drawing_gad",
        re.compile(r"^\s*general arrangement drawing\b.{0,30}$|^\s*G\.?A\.?D\.?\s*(of|-|:).{0,40}$", re.I),
    ),
]
# a chapter heading: "7 Pavement Design", "Chapter 7: ...", "Annexure 3 - ...", or a bare known title
# chapter number then a Capitalised title; OCR may drop the space ("6Alignment"). Case-sensitive on the
# title letter so body lines such as "7 days of counts" are not taken for headings.
_NUMBERED = re.compile(r"^(?i:chapter\s*)?\d{1,2}(\s*[:.-])?\s*[A-Z]")
_SUBNUMBERED = re.compile(r"^\d{1,2}\.\d+")


def running_lines(doc: DocumentData, threshold: float = 0.4) -> set[str]:
    if len(doc.pages) < 3:
        return set()
    counts: Counter[str] = Counter()
    for p in doc.pages:
        lines = {_norm_page_line(ln) for ln in p.text.splitlines() if ln.strip()}
        counts.update(lines)
    return {ln for ln, c in counts.items() if c / len(doc.pages) > threshold}


def _norm_page_line(line: str) -> str:
    # page numbers vary per page and OCR drops punctuation ("|"): normalise both away so running
    # headers/footers are recognised as repeats
    return re.sub(r"\d+", "#", re.sub(r"[^a-z0-9]+", " ", line.lower())).strip()


def heading_section(line: str) -> str | None:
    text = " ".join(line.split())
    if len(text) > 90 or _SUBNUMBERED.match(text):
        return None
    for section, pat in _HEADING_RULES:
        if pat.search(text):
            return section
    return None


def classify_page(
    page: PageData, ignore: set[str], prev: str | None, first_page: bool
) -> tuple[str | None, float]:
    for ln in page.text.splitlines():
        for section, pat in _DRAWING_RULES:
            if pat.match(ln):
                return section, 0.95
    lines = [ln for ln in page.text.splitlines() if ln.strip() and _norm_page_line(ln) not in ignore]
    if first_page and re.search(r"detailed project report", " ".join(lines[:15]), re.I):
        return "cover", 0.9
    for i, ln in enumerate(lines[:6]):
        is_heading = i == 0 or _NUMBERED.match(ln.strip()) or ln.strip().lower().startswith("annex")
        if is_heading and (sec := heading_section(ln)):
            return sec, 0.95
    if prev:
        return prev, 0.7
    return None, 0.0


def classify_document(doc: DocumentData, llm: LLMClient | None = None) -> None:
    """Sets page.section / page.section_conf in place."""
    if doc.kind == "xlsx":
        return
    ignore = running_lines(doc)
    prev: str | None = None
    unresolved: list[PageData] = []
    for i, page in enumerate(doc.pages):
        sec, conf = classify_page(page, ignore, prev, i == 0)
        if sec is None:
            unresolved.append(page)
        else:
            page.section, page.section_conf = sec, conf
            prev = sec
    if unresolved and llm is not None:
        _llm_classify(doc.filename, unresolved, llm)
    for page in doc.pages:
        if page.section is None:
            page.section, page.section_conf = "unknown", 0.0


_SCHEMA = {
    "type": "object",
    "properties": {
        "section": {"type": "string", "enum": SECTIONS},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["section", "confidence"],
}


def _llm_classify(filename: str, pages: list[PageData], llm: LLMClient) -> None:
    system, version = load_prompt("section_classifier")
    for page in pages:
        try:
            out = llm.structured(
                task="classify_page",
                schema=_SCHEMA,
                system=system,
                role="classify",
                prompt_version=version,
                user=f"Volume: {filename}\nPage {page.page_no} text:\n{page.text[:1500]}",
            )
        except LLMUnavailable:
            return
        if out.get("section") in SECTIONS:
            page.section, page.section_conf = out["section"], float(out.get("confidence", 0.5))
