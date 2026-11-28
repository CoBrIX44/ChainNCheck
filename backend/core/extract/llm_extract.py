"""LLM fallback: ask for required facts that deterministic extractors did not find.

Only runs for keys still missing after tables/prose/drawings. The model must return a verbatim
quote and page; facts whose quote is not on that page are dropped (hallucination guard).
"""

from __future__ import annotations

from core.extract.facts import Fact
from core.extract.values import km, num
from core.ingest.types import DocumentData
from core.llm import LLMClient, LLMUnavailable, load_prompt

# section → {key: description}
REQUIRED: dict[str, dict[str, str]] = {
    "executive_summary": {
        "project.length_km": "total project length in km",
        "project.tpc_cr": "Total Project Cost in Rs crore",
        "project.start_km": "start chainage of the project (km x+yyy)",
        "project.end_km": "end chainage of the project (km x+yyy)",
    },
    "traffic": {
        "traffic.cvpd": "commercial vehicles per day used for design (opening year)",
        "traffic.growth_rate_pct": "adopted traffic growth rate in % per annum",
    },
    "pavement": {
        "pavement.design_msa": "design traffic in million standard axles (msa)",
        "pavement.cbr": "design subgrade CBR in %",
        "pavement.code_ref": "IRC code (with year) used for pavement design, e.g. IRC:37-2018",
        "pavement.cvpd": "commercial vehicles per day used as pavement design input",
        "pavement.vdf": "vehicle damage factor adopted",
        "pavement.ldf": "lane distribution factor adopted",
    },
    "design_standards": {
        "design.carriageway_w": "carriageway width per direction in metres",
        "design.paved_shoulder_w": "paved shoulder width in metres",
    },
}

_SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": ["number", "string"]},
                    "unit": {"type": "string"},
                    "page": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["key", "value", "page", "quote"],
            },
        }
    },
    "required": ["facts"],
}
MAX_CHARS = 14000


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def fill_missing(doc: DocumentData, facts: list[Fact], llm: LLMClient | None) -> list[Fact]:
    if llm is None:
        return []
    have = {f.key for f in facts}
    system, version = load_prompt("fact_extractor")
    out: list[Fact] = []
    for section, wanted in REQUIRED.items():
        missing = {k: d for k, d in wanted.items() if k not in have}
        pages = [p for p in doc.pages if p.section == section]
        if not missing or not pages:
            continue
        body, size = [], 0
        for p in pages:
            chunk = f"[page {p.page_no}]\n{p.text}\n"
            if size + len(chunk) > MAX_CHARS:
                break
            body.append(chunk)
            size += len(chunk)
        user = (
            "Facts to find:\n" + "\n".join(f"- {k}: {d}" for k, d in missing.items()) + "\n\n" + "".join(body)
        )
        try:
            res = llm.structured(
                task="extract_facts",
                schema=_SCHEMA,
                system=system,
                user=user,
                role="extract",
                prompt_version=version,
            )
        except LLMUnavailable:
            return out
        by_page = {p.page_no: p for p in pages}
        for item in res.get("facts", []):
            key, page = item.get("key"), by_page.get(item.get("page", -1))
            quote = str(item.get("quote", ""))
            if key not in missing or page is None or not quote or _norm(quote) not in _norm(page.text):
                continue
            raw = item["value"]
            try:
                val: float | str = (
                    km(str(raw))
                    if key.endswith(("start_km", "end_km"))
                    else raw
                    if key.endswith("code_ref")
                    else num(str(raw))
                )
            except ValueError:
                continue
            out.append(
                Fact(
                    key=key,
                    value=val,
                    doc=doc.filename,
                    page=page.page_no,
                    bbox=page.find_bbox(quote[:25]),
                    quote=quote,
                    unit=item.get("unit"),
                    section=section,
                    extractor="llm_fact_extractor",
                    extractor_version=version,
                    confidence=0.75,
                )
            )
    return out
