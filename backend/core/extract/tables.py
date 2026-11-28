"""Table → facts engine.

A `TableSpec` describes an entity table (structures, curves, ...): which header synonyms identify
each field, how to parse values, which fields are required. Header matching is deterministic; when
no spec matches a table on a page whose section expects one, the LLM *table interpreter* may map
the headers (column indices only — values are still parsed by code).

Two-column "label | value" tables are handled by `KVSpec` entries keyed on the row label.
Continuation tables without a repeated header are attached to the previous page's spec.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import cast

from core.extract.facts import Fact, Value
from core.extract.values import PARSERS, km_range
from core.ingest.types import DocumentData, PageData, Table
from core.llm import LLMClient, LLMUnavailable, load_prompt

EXTRACTOR_VERSION = "1"


@dataclass
class Col:
    patterns: list[str]
    parser: str = "text"
    required: bool = False

    def matches(self, header: str) -> bool:
        h = " ".join(header.lower().split())
        return any(re.search(p, h) for p in self.patterns)


@dataclass
class TableSpec:
    entity: str  # facts get key "<entity>.<field>"
    columns: dict[str, Col]
    sections: set[str] | None = None
    id_field: str | None = None  # column providing the entity id; None → running index
    id_pattern: str | None = None  # regex an id must match (also used to detect continuations)
    chainage: tuple[str, str] | str | None = None  # field(s) giving the row's chainage range

    def match(self, header: list[str]) -> dict[str, int] | None:
        mapping: dict[str, int] = {}
        used: set[int] = set()
        for fname, col in self.columns.items():
            for j, h in enumerate(header):
                if j not in used and col.matches(h):
                    mapping[fname] = j
                    used.add(j)
                    break
        if all(f in mapping for f, c in self.columns.items() if c.required):
            return mapping
        return None


@dataclass
class KV:
    key: str
    patterns: list[str]
    parser: str = "num"
    sections: set[str] | None = None
    unit: str | None = None

    def matches(self, label: str, section: str | None) -> bool:
        if self.sections and section not in self.sections:
            return False
        lab = " ".join(label.lower().split())
        return any(re.search(p, lab) for p in self.patterns)


@dataclass
class _Ctx:
    doc: DocumentData
    llm: LLMClient | None
    counters: dict[str, int] = field(default_factory=dict)
    last: tuple[int, TableSpec, dict[str, int], int] | None = None  # page, spec, mapping, ncols


def _chainage_of(spec: TableSpec, parsed: dict[str, object]) -> tuple[float | None, float | None]:
    if spec.chainage is None:
        return None, None
    if isinstance(spec.chainage, str):
        v = parsed.get(spec.chainage)
        return (float(v), float(v)) if isinstance(v, int | float) else (None, None)
    a, b = (parsed.get(spec.chainage[0]), parsed.get(spec.chainage[1]))
    return (
        float(a) if isinstance(a, int | float) else None,
        float(b) if isinstance(b, int | float) else None,
    )


def rows_to_facts(
    table: Table,
    page: PageData,
    doc: str,
    spec: TableSpec,
    mapping: dict[str, int],
    ctx: _Ctx,
    rows: Iterable[tuple[int, list[str]]],
    extractor: str,
) -> list[Fact]:
    out: list[Fact] = []
    pending: list[tuple[int, dict[str, object], dict[str, str]]] = []
    for i, row in rows:
        parsed: dict[str, object] = {}
        raw: dict[str, str] = {}
        for fname, j in mapping.items():
            if j >= len(row):
                continue
            cell = row[j]
            col = spec.columns[fname]
            try:
                if col.parser == "kmrange":
                    a, b = km_range(cell)
                    parsed["from_km"], parsed["to_km"] = a, b
                    raw["from_km"] = raw["to_km"] = cell
                else:
                    parsed[fname] = PARSERS[col.parser](cell)
                    raw[fname] = cell
            except ValueError:
                continue
        if not all(f in parsed for f, c in spec.columns.items() if c.required and c.parser != "kmrange"):
            continue
        pending.append((i, parsed, raw))

    if spec.id_field and table.source == "ocr":
        repair_ids([p for _, p, _ in pending], spec.id_field)

    for i, parsed, raw in pending:
        flags: list[str] = []
        if spec.id_field:
            ent = str(parsed.get(spec.id_field, "")).strip()
            if not ent or (spec.id_pattern and not re.fullmatch(spec.id_pattern, ent)):
                continue
            if parsed.get("_id_repaired"):
                flags.append(f"ocr_id_repaired:{parsed['_id_repaired']}")
        else:
            ctx.counters[spec.entity] = ctx.counters.get(spec.entity, 0) + 1
            ent = str(ctx.counters[spec.entity])
        parsed.pop("_id_repaired", None)
        ch0, ch1 = _chainage_of(spec, parsed)
        for fname, val in parsed.items():
            if fname == spec.id_field:
                continue
            j = mapping.get(fname, mapping.get("stretch", 0))
            out.append(
                Fact(
                    key=f"{spec.entity}.{fname}",
                    value=cast(Value, val),
                    entity=ent,
                    doc=doc,
                    page=page.page_no,
                    bbox=table.cell_bbox(i, j),
                    quote=raw.get(fname, ""),
                    section=page.section,
                    chainage_from=ch0,
                    chainage_to=ch1,
                    confidence=0.9 if table.source == "pdf" else 0.8 * (page.ocr_conf or 1.0),
                    extractor=extractor,
                    extractor_version=EXTRACTOR_VERSION,
                    flags=list(flags),
                )
            )
    return out


_LOOKALIKE = {"5": "S", "0": "O", "1": "I", "8": "B", "2": "Z", "6": "G", "4": "A"}


def repair_ids(rows: list[dict[str, object]], id_field: str) -> None:
    """OCR id repair: if most ids in a column share a letter prefix ('S1', 'S2', ...), an id that
    lacks it but becomes prefixed after mapping look-alike digits ('54' -> 'S4') is repaired."""
    ids = [str(r.get(id_field, "")) for r in rows]
    prefixes = [m.group(0) for i in ids if (m := re.match(r"[A-Z]+", i))]
    if not prefixes:
        return
    top = max(set(prefixes), key=prefixes.count)
    if prefixes.count(top) < 0.6 * len(ids):
        return
    for r, i in zip(rows, ids, strict=True):
        if i.startswith(top) or len(i) <= len(top):
            continue
        head = "".join(_LOOKALIKE.get(c, c) for c in i[: len(top)])
        if head == top:
            r[id_field] = top + i[len(top) :]
            r["_id_repaired"] = i


def kv_facts(table: Table, page: PageData, doc: str, kvs: list[KV]) -> list[Fact]:
    out: list[Fact] = []
    rows = [(-1, table.header)] + list(enumerate(table.rows))
    for i, row in rows:
        cells = [c for c in row if c.strip()]
        if len(cells) < 2:
            continue
        label, value = row[0], row[-1]
        for kv in kvs:
            if not kv.matches(label, page.section):
                continue
            try:
                val = PARSERS[kv.parser](value)
            except ValueError:
                continue
            bbox = table.cell_bbox(i, len(row) - 1) if i >= 0 else page.find_bbox(value)
            out.append(
                Fact(
                    key=kv.key,
                    value=cast(Value, val),
                    doc=doc,
                    page=page.page_no,
                    bbox=bbox,
                    quote=value,
                    unit=kv.unit,
                    section=page.section,
                    extractor="kv_table",
                    confidence=0.9 if table.source == "pdf" else 0.8 * (page.ocr_conf or 1.0),
                    extractor_version=EXTRACTOR_VERSION,
                    label=" ".join(label.split()),
                )
            )
            break
    return out


_INTERP_SCHEMA = {
    "type": "object",
    "properties": {"columns": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}}},
    "required": ["columns"],
}


def _interpret(table: Table, spec: TableSpec, llm: LLMClient) -> dict[str, int] | None:
    system, version = load_prompt("table_interpreter")
    fields = {f: c.patterns[0] for f, c in spec.columns.items()}
    sample = "\n".join(" | ".join(r) for r in table.rows[:3])
    user = (
        f"Target entity: {spec.entity}\nFields (with a hint pattern): {fields}\n"
        f"Headers: {table.header}\nSample rows:\n{sample}"
    )
    try:
        out = llm.structured(
            task="map_columns",
            schema=_INTERP_SCHEMA,
            system=system,
            user=user,
            role="extract",
            prompt_version=version,
        )
    except LLMUnavailable:
        return None
    cols = {
        k: int(v)
        for k, v in out.get("columns", {}).items()
        if k in spec.columns and isinstance(v, int) and 0 <= v < len(table.header)
    }
    if len(set(cols.values())) != len(cols):
        return None
    return cols if all(f in cols for f, c in spec.columns.items() if c.required) else None


def extract_tables(
    doc: DocumentData, specs: list[TableSpec], kvs: list[KV], llm: LLMClient | None = None
) -> list[Fact]:
    ctx = _Ctx(doc, llm)
    facts: list[Fact] = []
    for page in doc.pages:
        for table in page.tables:
            facts.extend(_one_table(table, page, specs, kvs, ctx))
    return facts


def _one_table(table: Table, page: PageData, specs: list[TableSpec], kvs: list[KV], ctx: _Ctx) -> list[Fact]:
    doc = ctx.doc.filename
    ncols = len(table.header)
    # 1. best-fitting spec (most columns matched) among those whose required columns all match
    candidates = []
    for order, spec in enumerate(specs):
        if spec.sections and page.section not in spec.sections:
            continue
        mapping = spec.match(table.header)
        if mapping:
            candidates.append((-len(mapping), order, spec, mapping))
    if candidates:
        _, _, spec, mapping = min(candidates, key=lambda c: (c[0], c[1]))
        ctx.last = (page.page_no, spec, mapping, ncols)
        return rows_to_facts(table, page, doc, spec, mapping, ctx, enumerate(table.rows), "table")
    # 2. headerless continuation of the previous page's table
    if ctx.last and ctx.last[0] == page.page_no - 1 and ctx.last[3] == ncols:
        _, spec, mapping, _ = ctx.last
        id_col = mapping.get(spec.id_field) if spec.id_field else None
        first_id = table.header[id_col] if id_col is not None else ""
        if spec.id_pattern and re.fullmatch(spec.id_pattern, first_id.strip()):
            ctx.last = (page.page_no, spec, mapping, ncols)
            rows = [(-1, table.header)] + list(enumerate(table.rows))
            return rows_to_facts(table, page, doc, spec, mapping, ctx, rows, "table_continuation")
    # 3. label | value table
    if len([h for h in table.header if h.strip()]) == 2 or ncols == 2:
        kvf = kv_facts(table, page, doc, kvs)
        if kvf:
            return kvf
    # 4. LLM table interpreter, for sections that expect a known table type
    if ctx.llm is not None:
        for spec in specs:
            if spec.sections and page.section in spec.sections:
                mapping = _interpret(table, spec, ctx.llm)
                if mapping:
                    ctx.last = (page.page_no, spec, mapping, ncols)
                    return rows_to_facts(
                        table, page, doc, spec, mapping, ctx, enumerate(table.rows), "table_llm_mapped"
                    )
    return []
