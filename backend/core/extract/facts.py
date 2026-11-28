"""The Fact: one value read from one place, with provenance.

Key conventions (see also eval/extract_eval.py, which checks them against ground truth):
  scalar facts        key="project.length_km", entity=None
  entity attributes   key="structure.chainage", entity="MNB-5"
  mentions            key="mention.nh_number", value="NH-1187" (every occurrence)
Chainages are float km; widths/lengths metres; money in Rs crore unless the key says otherwise.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from core.ingest.types import BBox

Value = float | int | str | bool


@dataclass
class Fact:
    key: str
    value: Value
    doc: str
    page: int | None = None  # 1-based, PDFs
    cell: str | None = None  # "Sheet!B4", workbooks
    bbox: BBox | None = None
    quote: str = ""
    unit: str | None = None
    entity: str | None = None
    section: str | None = None
    chainage_from: float | None = None
    chainage_to: float | None = None
    confidence: float = 0.9
    extractor: str = ""
    extractor_version: str = "1"
    flags: list[str] = field(default_factory=list)  # verification problems only
    label: str | None = None  # row label / header the value was read under

    @property
    def entity_type(self) -> str | None:
        return self.key.split(".", 1)[0] if self.entity is not None else None

    @property
    def field(self) -> str:
        return self.key.split(".", 1)[1] if "." in self.key else self.key

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
