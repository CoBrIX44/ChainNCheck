"""Per-document extraction orchestration."""

from __future__ import annotations

import re

from core.extract.boq import extract_boq
from core.extract.drawings import extract_drawings
from core.extract.facts import Fact
from core.extract.llm_extract import fill_missing
from core.extract.prose import extract_mentions, extract_prose
from core.extract.specs import KV_SPECS, TABLE_SPECS
from core.extract.tables import extract_tables
from core.ingest.types import DocumentData
from core.llm import LLMClient


def _derived(facts: list[Fact]) -> list[Fact]:
    """Scalar facts implied by table rows (same provenance as the source cell)."""
    out: list[Fact] = []
    heads = {f.entity: f for f in facts if f.key == "cost_head.head"}
    for f in facts:
        if f.key != "cost_head.amount_cr" or f.entity not in heads:
            continue
        head = str(heads[f.entity].value).lower()
        key = None
        if re.search(r"total project cost|\btpc\b|grand total", head):
            key = "cost.tpc_cr"
        elif re.search(r"civil (construction )?cost|cost of civil works", head):
            key = "cost.civil_cr"
        if key:
            out.append(
                Fact(
                    **{
                        **f.to_dict(),
                        "key": key,
                        "entity": None,
                        "extractor": "derived:cost_head",
                        "flags": list(f.flags),
                    }
                )
            )
    return out


def extract_document(doc: DocumentData, llm: LLMClient | None = None) -> list[Fact]:
    if doc.error:
        return []
    if doc.kind == "xlsx":
        return extract_boq(doc)
    facts = extract_tables(doc, TABLE_SPECS, KV_SPECS, llm)
    facts += extract_prose(doc)
    facts += extract_drawings(doc)
    facts += extract_mentions(doc)
    facts += _derived(facts)
    facts += fill_missing(doc, facts, llm)
    return facts
