"""OCR fallback for scanned pages (RapidOCR = PaddleOCR models on ONNX Runtime, CPU, offline).

Tables on scanned pages are rebuilt from OCR text lines: rows by vertical clustering, columns from
the table's *ruling lines* detected in the page image (OCR often merges adjacent cells into one
line, so text positions alone are not enough). Lines crossing a rule are split at the rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from statistics import median
from typing import Protocol

import numpy as np
import pymupdf

from core.ingest.types import BBox, Span, Table

OCR_DPI = 150
_CAPS_L = re.compile(r"\b[A-Z][A-Zl]*l[A-Zl]*[A-Z]\b")


def fix_ocr_text(t: str) -> str:
    """Repair common OCR confusions that break pattern matching (e.g. 'ElRR' -> 'EIRR')."""
    t = t.translate(_CHAR_FIX)
    return _CAPS_L.sub(lambda m: m.group(0).replace("l", "I"), t)


_CHAR_FIX = str.maketrans({"×": "x", "✕": "x", "�": "x", "–": "-", "—": "-"})


@dataclass
class VRule:
    x: float
    y0: float
    y1: float


@dataclass
class OcrResult:
    spans: list[Span]
    vrules: list[VRule] = field(default_factory=list)


class OcrEngine(Protocol):
    def __call__(self, page: pymupdf.Page) -> OcrResult: ...


def vertical_rules(gray: np.ndarray, scale: float, min_len_px: int = 40) -> list[VRule]:
    """Find long vertical dark segments (table rules). Returns them in PDF coordinates."""
    dark = gray < 200  # table rules are often thin light-grey lines; paper is ~255
    h, w = dark.shape
    found: list[tuple[int, int, int]] = []
    for x in range(w):
        col = dark[:, x]
        if col.sum() < min_len_px:
            continue
        # longest run of dark pixels in this column
        padded = np.concatenate(([0], col.view(np.int8), [0]))
        d = np.diff(padded)
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        lengths = ends - starts
        k = int(lengths.argmax())
        if lengths[k] >= min_len_px:
            found.append((x, int(starts[k]), int(ends[k])))
    rules: list[VRule] = []
    for x, y0, y1 in found:  # merge neighbouring pixel columns of the same rule
        if rules and x * scale - rules[-1].x <= 3 * scale:
            r = rules[-1]
            r.y0, r.y1 = min(r.y0, y0 * scale), max(r.y1, y1 * scale)
            continue
        rules.append(VRule(x * scale, y0 * scale, y1 * scale))
    return rules


class RapidOcrEngine:
    def __init__(self, threads: int | None = None) -> None:
        """`threads` caps ONNX Runtime's per-engine threads; when several OCR processes run in parallel,
        threads x processes should not exceed the core count or they oversubscribe the CPU."""
        import logging

        from rapidocr import RapidOCR

        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        params = None
        if threads:
            params = {
                "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
        self._engine = RapidOCR(params=params)

    def __call__(self, page: pymupdf.Page) -> OcrResult:
        pix = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csRGB)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
        k = 72 / OCR_DPI
        out = self._engine(img)
        spans: list[Span] = []
        if out.boxes is not None:
            for box, txt, score in zip(out.boxes, out.txts, out.scores, strict=False):
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                spans.append(
                    Span(
                        fix_ocr_text(str(txt)),
                        (min(xs) * k, min(ys) * k, max(xs) * k, max(ys) * k),
                        float(score),
                    )
                )
        spans.sort(key=lambda s: (round(s.bbox[1] / 4), s.bbox[0]))
        gray = img.mean(axis=2)
        return OcrResult(spans, vertical_rules(gray, k))


@lru_cache(maxsize=1)
def default_engine() -> RapidOcrEngine:
    return RapidOcrEngine()


def needs_ocr(page: pymupdf.Page, text: str) -> bool:
    """Scanned page heuristic: (almost) no text layer but the page carries images."""
    return len(text.strip()) < 40 and bool(page.get_images(full=False))


# ---------------------------------------------------------------- table reconstruction
def group_rows(spans: list[Span], tol: float | None = None) -> list[list[Span]]:
    """Cluster spans into visual rows by vertical centre."""
    if not spans:
        return []
    heights = [s.bbox[3] - s.bbox[1] for s in spans]
    tol = tol if tol is not None else max(3.0, median(heights) * 0.6)
    rows: list[list[Span]] = []
    for s in sorted(spans, key=lambda s: (s.bbox[1] + s.bbox[3]) / 2):
        cy = (s.bbox[1] + s.bbox[3]) / 2
        if rows:
            last = rows[-1]
            lcy = median((x.bbox[1] + x.bbox[3]) / 2 for x in last)
            if abs(cy - lcy) <= tol:
                last.append(s)
                continue
        rows.append([s])
    return [sorted(r, key=lambda s: s.bbox[0]) for r in rows]


def split_at(span: Span, xs: list[float]) -> list[Span]:
    """Split a text line at x positions it crosses, cutting at the nearest space."""
    x0, x1 = span.bbox[0], span.bbox[2]
    cuts = [x for x in xs if x0 + 4 < x < x1 - 4]
    if not cuts:
        return [span]
    text, parts, start_ch, start_x = span.text, [], 0, x0
    for x in cuts:
        ch = round((x - x0) / (x1 - x0) * len(text))
        spaces = [i for i, c in enumerate(text) if c == " " and start_ch < i < len(text)]
        if spaces:
            ch = min(spaces, key=lambda i: abs(i - ch))
        if ch <= start_ch:
            continue
        parts.append(Span(text[start_ch:ch].strip(), (start_x, span.bbox[1], x, span.bbox[3]), span.conf))
        start_ch, start_x = ch, x
    parts.append(Span(text[start_ch:].strip(), (start_x, span.bbox[1], x1, span.bbox[3]), span.conf))
    return [p for p in parts if p.text]


def column_bounds(block: list[list[Span]], rule_xs: list[float], min_gap: float = 4.0) -> list[float]:
    """Column boundaries for a block of rows.

    Primary signal: x-ranges that (almost) no row covers with text ("whitespace rivers"); a cell
    merged by OCR in a few rows does not hide a river that the other rows show. Ruling lines found in
    the image are added when they don't duplicate a river.
    """
    x_min = min(s.bbox[0] for r in block for s in r)
    x_max = max(s.bbox[2] for r in block for s in r)
    n = int(x_max - x_min) + 1
    cover = np.zeros(n, dtype=np.int32)
    for r in block:
        row_mask = np.zeros(n, dtype=bool)
        for s in r:
            row_mask[int(s.bbox[0] - x_min) : int(s.bbox[2] - x_min) + 1] = True
        cover += row_mask
    limit = max(1, int(len(block) * 0.2))
    free = cover <= limit
    seps: list[float] = []
    k = 0
    while k < n:
        if free[k]:
            j = k
            while j < n and free[j]:
                j += 1
            if j - k >= min_gap and k > 0 and j < n:
                # just before the next column's text: cell text is left-aligned in most tables,
                # and long headers/labels spill rightwards into the gap, not leftwards
                seps.append(x_min + j - 2)
            k = j
        else:
            k += 1
    for x in rule_xs:
        idx = int(x - x_min)
        crosses_text = 0 <= idx < n and not free[idx]
        if x_min + 4 < x < x_max - 4 and crosses_text and all(abs(x - s) > 10 for s in seps):
            seps.append(x)
    return [x_min - 2, *sorted(seps), x_max + 2]


def tables_from_spans(
    spans: list[Span], page_no: int, page_width: float, vrules: list[VRule] | None = None
) -> list[Table]:
    """Rebuild tables: a run of >= 3 consecutive visual rows with >= 2 cells (or ruled columns)."""
    rows = group_rows(spans)
    vrules = vrules or []
    tables: list[Table] = []

    def rules_for(y0: float, y1: float) -> list[float]:
        need = (y1 - y0) * 0.6
        xs = sorted(r.x for r in vrules if min(r.y1, y1) - max(r.y0, y0) >= need)
        return xs

    def is_tabular(r: list[Span]) -> bool:
        if len(r) >= 2:
            return True
        cy = (r[0].bbox[1] + r[0].bbox[3]) / 2
        return len(rules_for(cy - 2, cy + 2)) >= 3

    i = 0
    while i < len(rows):
        if not is_tabular(rows[i]):
            i += 1
            continue
        j = i
        while j < len(rows) and is_tabular(rows[j]):
            j += 1
        block = rows[i:j]
        if len(block) >= 3:
            y0 = min(s.bbox[1] for s in block[0])
            y1 = max(s.bbox[3] for s in block[-1])
            bounds = column_bounds(block, rules_for(y0, y1))
            ncol = len(bounds) - 1
            grid: list[list[str]] = []
            bboxes: list[BBox] = []
            cells_bb: list[list[BBox | None]] = []
            for r in block:
                cells = [""] * ncol
                for s in (p for sp in r for p in split_at(sp, bounds[1:-1])):
                    cx = (s.bbox[0] + s.bbox[2]) / 2
                    c = max(0, min(ncol - 1, next((k for k in range(ncol) if cx < bounds[k + 1]), ncol - 1)))
                    cells[c] = f"{cells[c]} {s.text}".strip()
                grid.append(cells)
                ry0, ry1 = min(s.bbox[1] for s in r), max(s.bbox[3] for s in r)
                bboxes.append((bounds[0], ry0, bounds[-1], ry1))
                cells_bb.append([(bounds[k], ry0, bounds[k + 1], ry1) for k in range(ncol)])
            tables.append(
                Table(
                    page_no=page_no,
                    bbox=(bounds[0], bboxes[0][1], bounds[-1], bboxes[-1][3]),
                    header=grid[0],
                    rows=grid[1:],
                    row_bboxes=bboxes[1:],
                    cell_bboxes=cells_bb[1:],
                    source="ocr",
                    header_bboxes=list(cells_bb[0]),
                )
            )
        i = max(j, i + 1)
    return tables
