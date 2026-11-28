"""PDF parsing: text layer + word boxes + ruled tables; OCR for scanned pages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf

from core.ingest.ocr import OcrEngine, default_engine, needs_ocr, tables_from_spans
from core.ingest.types import BBox, DocumentData, PageData, Span, Table

ProgressFn = Callable[[int, int], None]
# Expand typographic ligatures ("ﬁ" -> "fi") so words in typeset DPRs match patterns and quotes.
TEXT_FLAGS = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES


def _clean(cell: object) -> str:
    return " ".join(str(cell).split()) if cell is not None else ""


def _pdf_tables(page: pymupdf.Page, page_no: int) -> list[Table]:
    out: list[Table] = []
    try:
        found = page.find_tables()
    except Exception:  # noqa: BLE001 - table finder is best effort
        return out
    for tb in found.tables:
        data = tb.extract()
        if len(data) < 2:
            continue
        header = [_clean(c) for c in data[0]]
        rows = [[_clean(c) for c in r] for r in data[1:]]
        row_boxes: list[BBox] = []
        cell_boxes: list[list[BBox | None]] = []
        for r in tb.rows[1:]:
            row_boxes.append(tuple(r.bbox))
            cell_boxes.append([tuple(c) if c else None for c in r.cells])
        out.append(
            Table(
                page_no=page_no,
                bbox=tuple(tb.bbox),
                header=header,
                rows=rows,
                row_bboxes=row_boxes,
                cell_bboxes=cell_boxes,
                source="pdf",
                header_bboxes=[tuple(c) if c else None for c in tb.rows[0].cells],
            )
        )
    return out


def parse_pdf(
    path: Path, ocr: OcrEngine | None = None, progress: ProgressFn | None = None, allow_ocr: bool = True
) -> DocumentData:
    doc_data = DocumentData(filename=path.name, kind="pdf")
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001
        doc_data.error = f"cannot open PDF: {exc}"
        return doc_data
    if doc.needs_pass:
        doc_data.error = "PDF is password-protected"
        return doc_data
    with doc:
        total = len(doc)
        for i, page in enumerate(doc, 1):
            text = page.get_text("text", flags=TEXT_FLAGS)
            if allow_ocr and needs_ocr(page, text):
                engine = ocr or default_engine()
                res = engine(page)
                spans = res.spans
                conf = sum(s.conf for s in spans) / len(spans) if spans else 0.0
                text = "\n".join(s.text for s in spans)
                tables = tables_from_spans(spans, i, page.rect.width, res.vrules)
                pd = PageData(
                    i, page.rect.width, page.rect.height, text, spans, tables, is_ocr=True, ocr_conf=conf
                )
            else:
                words = page.get_text("words", flags=TEXT_FLAGS)
                spans = [Span(w[4], (w[0], w[1], w[2], w[3])) for w in words]
                pd = PageData(i, page.rect.width, page.rect.height, text, spans, _pdf_tables(page, i))
            doc_data.pages.append(pd)
            if progress:
                progress(i, total)
    return doc_data


def render_page_png(path: Path, page_no: int, dpi: int = 110) -> bytes:
    with pymupdf.open(path) as doc:
        return bytes(doc[page_no - 1].get_pixmap(dpi=dpi).tobytes("png"))
