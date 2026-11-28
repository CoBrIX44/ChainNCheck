"""What a check can see: the project model, page inventory, KB, optional LLM and page text."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core.llm import LLMClient
from core.model.builder import ProjectModel


@dataclass
class PageRef:
    doc: str
    page: int
    section: str | None


@dataclass
class ReviewContext:
    model: ProjectModel
    pages: list[PageRef]
    kb: dict[str, Any]
    llm: LLMClient | None = None
    page_text: Callable[[str, int], str] | None = None
    _sections: dict[str, list[PageRef]] | None = field(default=None, repr=False)

    def sections(self) -> dict[str, list[PageRef]]:
        if self._sections is None:
            s: dict[str, list[PageRef]] = defaultdict(list)
            for p in self.pages:
                if p.section:
                    s[p.section].append(p)
            self._sections = dict(s)
        return self._sections

    def main_doc(self) -> str | None:
        """The PDF volume holding most report chapters (used as context evidence for 'missing' items)."""
        counts: dict[str, int] = defaultdict(int)
        for p in self.pages:
            if p.section and not p.section.startswith(("drawing_", "annex_")):
                counts[p.doc] += 1
        return max(counts, key=lambda d: counts[d]) if counts else None
