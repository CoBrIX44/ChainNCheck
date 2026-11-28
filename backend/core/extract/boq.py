"""BOQ / estimate workbook extraction. Amounts in a workbook are Rs (not crore) — keys say `_rs`."""

from __future__ import annotations

import re

from core.extract.facts import Fact
from core.extract.values import num
from core.ingest.types import Cell, DocumentData, SheetData

_HDR = {
    "item_no": [r"^item\s*(no|number|code)?\.?$", r"^s\.?\s*no", r"^sl\.?\s*no"],
    "description": [r"description", r"particulars", r"^item$"],
    "unit": [r"^unit"],
    "qty": [r"quantity", r"^qty"],
    "rate": [r"^rate"],
    "amount": [r"amount", r"^cost"],
}
_NUMERIC = {"qty", "rate", "amount"}


def _as_text(v: object) -> str:
    return "" if v is None else " ".join(str(v).split())


def _header_map(row: list[Cell]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for f, pats in _HDR.items():
        for j, c in enumerate(row):
            h = _as_text(c.value).lower()
            if h and j not in mapping.values() and any(re.search(p, h) for p in pats):
                mapping[f] = j
                break
    return mapping if {"qty", "rate", "amount"} <= mapping.keys() else None


def _num(v: object) -> float | None:
    if isinstance(v, int | float) and not isinstance(v, bool):
        return float(v)
    try:
        return num(str(v)) if v not in (None, "") else None
    except ValueError:
        return None


def _bill_of(sheet: SheetData) -> str:
    for row in sheet.rows[:3]:
        for c in row:
            m = re.search(r"bill\s*(?:no\.?)?\s*([0-9A-Z]{1,3})\b", _as_text(c.value), re.I)
            if m:
                return m.group(1)
    m = re.search(r"(\d+)", sheet.name)
    return m.group(1) if m else sheet.name


def _fact(
    doc: str,
    sheet: SheetData,
    cell: Cell,
    key: str,
    value: float | str,
    entity: str | None,
    unit: str | None = None,
) -> Fact:
    return Fact(
        key=key,
        value=value,
        doc=doc,
        cell=f"{sheet.name}!{cell.ref}",
        quote=_as_text(cell.value),
        unit=unit,
        entity=entity,
        section="boq",
        extractor="boq_xlsx",
        confidence=0.95,
    )


def _cells_by_field(row: list[Cell], mapping: dict[str, int]) -> dict[str, Cell]:
    return {f: row[j] for f, j in mapping.items() if j < len(row)}


def extract_boq(doc: DocumentData) -> list[Fact]:
    facts: list[Fact] = []
    for sheet in doc.sheets:
        mapping: dict[str, int] | None = None
        bill = _bill_of(sheet)
        for row in sheet.rows:
            texts = [_as_text(c.value) for c in row]
            if mapping is None:
                mapping = _header_map(row)
                if mapping is None:
                    facts += _labelled_values(doc.filename, sheet, row, texts)
                continue
            cells = _cells_by_field(row, mapping)
            label = " ".join(texts).lower()
            amount_cell = cells.get("amount")
            total = _num(amount_cell.value) if amount_cell is not None else None
            if "total" in label and amount_cell is not None and total is not None:
                facts.append(_fact(doc.filename, sheet, amount_cell, "boq.bill_total_rs", total, bill, "Rs"))
                continue
            item_cell, qty_cell = cells.get("item_no"), cells.get("qty")
            item = _as_text(item_cell.value) if item_cell else ""
            if item_cell is None or not item or qty_cell is None or _num(qty_cell.value) is None:
                continue
            facts.append(_fact(doc.filename, sheet, item_cell, "boq_item.bill", bill, item))
            for f in ("description", "unit", "qty", "rate", "amount"):
                c = cells.get(f)
                if c is None or c.value in (None, ""):
                    continue
                val: float | str | None = _num(c.value) if f in _NUMERIC else _as_text(c.value)
                if val is None:
                    continue
                key = f"boq_item.{f}_rs" if f in {"rate", "amount"} else f"boq_item.{f}"
                facts.append(
                    _fact(doc.filename, sheet, c, key, val, item, "Rs" if f in {"rate", "amount"} else None)
                )
    return facts


def _labelled_values(doc: str, sheet: SheetData, row: list[Cell], texts: list[str]) -> list[Fact]:
    """Rows before/without an item header.

    E.g. 'Project length (km) | 48.6', 'Total civil cost | 5.4e9', abstract bill rows.
    """
    out: list[Fact] = []
    nums = [
        (c, _num(c.value)) for c in row if isinstance(c.value, int | float) and not isinstance(c.value, bool)
    ]
    if not nums:
        return out
    label = " ".join(t for t in texts if t and _num(t) is None).lower()
    cell, val = nums[-1]
    if val is None:
        return out
    if re.search(r"(project|total) length", label):
        out.append(_fact(doc, sheet, cell, "boq.project_length_km", val, None, "km"))
    elif re.search(r"total civil cost|grand total|total cost", label):
        out.append(_fact(doc, sheet, cell, "boq.civil_total_rs", val, None, "Rs"))
    elif len(row) >= 3 and re.fullmatch(r"[0-9A-Z]{1,3}", texts[0] or ""):
        out.append(_fact(doc, sheet, cell, "boq.abstract_bill_total_rs", val, texts[0], "Rs"))
    return out
