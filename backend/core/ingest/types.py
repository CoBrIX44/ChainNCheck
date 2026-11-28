"""Plain data structures produced by ingestion. Coordinates are PDF points, origin top-left."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

BBox = tuple[float, float, float, float]


@dataclass
class Span:
    """A word (digital PDFs) or a text line (OCR) with its box."""

    text: str
    bbox: BBox
    conf: float = 1.0


@dataclass
class Table:
    page_no: int
    bbox: BBox
    header: list[str]
    rows: list[list[str]]  # body rows only
    row_bboxes: list[BBox] = field(default_factory=list)
    cell_bboxes: list[list[BBox | None]] = field(default_factory=list)  # per body row, per column
    source: str = "pdf"  # pdf | ocr
    header_bboxes: list[BBox | None] = field(default_factory=list)

    def cell_bbox(self, i: int, j: int) -> BBox | None:
        """Box of body cell (i, j); i == -1 addresses the header row (a data row in continuations)."""
        if i < 0:
            return (self.header_bboxes[j] if j < len(self.header_bboxes) else None) or self.bbox
        if i < len(self.cell_bboxes) and j < len(self.cell_bboxes[i]):
            return self.cell_bboxes[i][j] or self.row_bbox(i)
        return self.row_bbox(i)

    def row_bbox(self, i: int) -> BBox | None:
        return self.row_bboxes[i] if 0 <= i < len(self.row_bboxes) else None


@dataclass
class PageData:
    page_no: int  # 1-based
    width: float
    height: float
    text: str
    spans: list[Span]
    tables: list[Table] = field(default_factory=list)
    is_ocr: bool = False
    ocr_conf: float | None = None
    section: str | None = None
    section_conf: float = 0.0

    def find_bbox(self, needle: str) -> BBox | None:
        """Box of `needle` on the page (case-insensitive), else None.

        Works for both span granularities: OCR lines (needle inside one span) and PDF words
        (needle spread over consecutive spans → union of their boxes).
        """
        n = " ".join(needle.lower().split())
        if not n:
            return None
        for s in self.spans:
            if n in s.text.lower():
                return s.bbox
        words = n.split()
        texts = [s.text.lower() for s in self.spans]
        for i in range(len(texts)):
            if not (texts[i].endswith(words[0]) or words[0] in texts[i]):
                continue
            j, k = i, 0
            while j < len(texts) and k < len(words) and (words[k] in texts[j] or texts[j] in words[k]):
                j, k = j + 1, k + 1
            if k == len(words):
                boxes = [self.spans[m].bbox for m in range(i, j)]
                return (
                    min(b[0] for b in boxes),
                    min(b[1] for b in boxes),
                    max(b[2] for b in boxes),
                    max(b[3] for b in boxes),
                )
        return None


@dataclass
class Cell:
    ref: str  # e.g. "B4"
    value: Any


@dataclass
class SheetData:
    name: str
    rows: list[list[Cell]]


@dataclass
class DocumentData:
    filename: str
    kind: str  # pdf | xlsx
    pages: list[PageData] = field(default_factory=list)
    sheets: list[SheetData] = field(default_factory=list)
    error: str | None = None

    def page(self, n: int) -> PageData:
        return self.pages[n - 1]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
