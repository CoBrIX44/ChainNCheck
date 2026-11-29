"""PDF parsing: text layer + word boxes + ruled tables; OCR for scanned pages."""

from __future__ import annotations

import atexit
import logging
import os
import threading
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import pymupdf

from core.ingest.ocr import OcrEngine, RapidOcrEngine, default_engine, needs_ocr, tables_from_spans
from core.ingest.types import BBox, DocumentData, PageData, Span, Table

ProgressFn = Callable[[int, int], None]
log = logging.getLogger(__name__)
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


def _page_data(page: pymupdf.Page, i: int, ocr: OcrEngine | None, allow_ocr: bool) -> PageData:
    text = page.get_text("text", flags=TEXT_FLAGS)
    if allow_ocr and needs_ocr(page, text):
        engine = ocr or default_engine()
        res = engine(page)
        spans = res.spans
        conf = sum(s.conf for s in spans) / len(spans) if spans else 0.0
        text = "\n".join(s.text for s in spans)
        tables = tables_from_spans(spans, i, page.rect.width, res.vrules)
        return PageData(i, page.rect.width, page.rect.height, text, spans, tables, is_ocr=True, ocr_conf=conf)
    words = page.get_text("words", flags=TEXT_FLAGS)
    spans = [Span(w[4], (w[0], w[1], w[2], w[3])) for w in words]
    return PageData(i, page.rect.width, page.rect.height, text, spans, _pdf_tables(page, i))


_WORKER_ENGINE: OcrEngine | None = None


def _parse_range(path: str, first: int, last: int, allow_ocr: bool, threads: int) -> list[PageData]:
    """Worker: parse pages first..last (1-based, inclusive). Top-level so it pickles for process pools.
    One OCR engine per worker process, with a capped thread count."""
    global _WORKER_ENGINE
    if _WORKER_ENGINE is None:
        _WORKER_ENGINE = RapidOcrEngine(threads=threads)
    with pymupdf.open(path) as doc:
        return [_page_data(doc[i - 1], i, _WORKER_ENGINE, allow_ocr) for i in range(first, last + 1)]


def _ocr_page_count(doc: pymupdf.Document) -> int:
    return sum(1 for page in doc if needs_ocr(page, page.get_text("text", flags=TEXT_FLAGS)))


def default_workers() -> int:
    env = os.environ.get("PARSE_WORKERS")
    if env:
        return max(1, int(env))
    # ONNX Runtime already spreads one OCR call over all cores; measured on 8C/16T, 4 processes x 4
    # threads beat both 1 x 16 (1.5x slower) and 8 x 2 (oversubscribed). See eval/perf.py.
    return max(1, min(4, (os.cpu_count() or 2) // 4))


def parse_pdf(
    path: Path,
    ocr: OcrEngine | None = None,
    progress: ProgressFn | None = None,
    allow_ocr: bool = True,
    workers: int | None = None,
) -> DocumentData:
    """Parse a PDF. Scanned documents (>= MIN_PARALLEL_OCR pages needing OCR) are split into page ranges
    OCR'd in parallel processes; digital pages are fast enough sequentially. Falls back to sequential
    where child processes are not allowed (e.g. inside a daemonic Celery prefork worker)."""
    doc_data = DocumentData(filename=path.name, kind="pdf")
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001
        doc_data.error = f"cannot open PDF: {exc}"
        return doc_data
    if doc.needs_pass:
        doc_data.error = "PDF is password-protected"
        return doc_data
    n_workers = workers if workers is not None else default_workers()
    with doc:
        total = len(doc)
        if (
            allow_ocr
            and ocr is None
            and n_workers > 1
            and total >= MIN_PARALLEL_OCR
            and _ocr_page_count(doc) >= MIN_PARALLEL_OCR
        ):
            pages = _parse_parallel(path, total, n_workers, allow_ocr, progress)
            if pages is not None:
                doc_data.pages = pages
                return doc_data
        for i, page in enumerate(doc, 1):
            doc_data.pages.append(_page_data(page, i, ocr, allow_ocr))
            if progress:
                progress(i, total)
    return doc_data


MIN_PARALLEL_OCR = 8
_POOL: tuple[ProcessPoolExecutor, int, int] | None = None  # (pool, workers, threads per worker)
_POOL_LOCK = threading.Lock()


def _pool(workers: int) -> tuple[ProcessPoolExecutor, int]:
    """One warm OCR process pool per process, reused across documents (spawning a pool per document
    re-imports the OCR stack and reloads models in every worker — slower than the OCR itself)."""
    global _POOL
    with _POOL_LOCK:
        if _POOL is None or _POOL[1] != workers:
            _shutdown_pool()
            threads = max(1, (os.cpu_count() or workers) // workers)
            _POOL = (ProcessPoolExecutor(max_workers=workers), workers, threads)
            atexit.register(_shutdown_pool)
        return _POOL[0], _POOL[2]


def _shutdown_pool() -> None:
    global _POOL
    if _POOL is not None:
        _POOL[0].shutdown(cancel_futures=True)
        _POOL = None


def _parse_parallel(
    path: Path, total: int, workers: int, allow_ocr: bool, progress: ProgressFn | None
) -> list[PageData] | None:
    # small chunks keep all workers busy to the end and give smooth progress
    size = max(2, min(12, -(-total // (workers * 3))))
    ranges = [(a, min(a + size - 1, total)) for a in range(1, total + 1, size)]
    results: dict[int, list[PageData]] = {}
    done = 0
    try:
        pool, threads = _pool(workers)
        futures = {pool.submit(_parse_range, str(path), a, b, allow_ocr, threads): a for a, b in ranges}
        for fut in as_completed(futures):
            chunk = fut.result()
            results[futures[fut]] = chunk
            done += len(chunk)
            if progress:
                progress(done, total)
    except (AssertionError, OSError, BrokenProcessPool) as exc:
        _shutdown_pool()
        # "daemonic processes are not allowed to have children" (AssertionError) and friends
        log.warning("parallel OCR unavailable (%s); parsing %s sequentially", exc, path.name)
        return None
    return [p for a in sorted(results) for p in results[a]]


def render_page_png(path: Path, page_no: int, dpi: int = 110) -> bytes:
    with pymupdf.open(path) as doc:
        return bytes(doc[page_no - 1].get_pixmap(dpi=dpi).tobytes("png"))
