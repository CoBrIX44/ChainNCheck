"""Excel (BOQ / estimate) parsing: values only (formulas evaluated by Excel's cached values)."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from core.ingest.types import Cell, DocumentData, SheetData


def parse_xlsx(path: Path) -> DocumentData:
    doc = DocumentData(filename=path.name, kind="xlsx")
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001
        doc.error = f"cannot open workbook: {exc}"
        return doc
    for ws in wb.worksheets:
        rows: list[list[Cell]] = []
        for row in ws.iter_rows():
            cells = [Cell(c.coordinate, c.value) for c in row if getattr(c, "coordinate", None)]
            if any(c.value not in (None, "") for c in cells):
                rows.append(cells)
        doc.sheets.append(SheetData(ws.title, rows))
    wb.close()
    return doc
