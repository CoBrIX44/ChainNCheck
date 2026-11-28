"""End-to-end package processing used by the worker and by the evaluation harness.

Phase 1 provides ingestion + extraction (`extract_package`). Phase 2 adds `review_package`
(checks → findings), which eval/run.py picks up automatically.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from core.extract.facts import Fact
from core.extract.run import extract_document
from core.extract.verify import verify
from core.ingest.classify import classify_document
from core.ingest.ocr import OcrEngine
from core.ingest.pdf import parse_pdf
from core.ingest.types import DocumentData
from core.ingest.xlsx import parse_xlsx
from core.llm import LLMClient
from core.model.builder import ProjectModel, build_model

if TYPE_CHECKING:
    from core.engine.types import Finding, Rule

SUPPORTED = {".pdf": "pdf", ".xlsx": "xlsx", ".xlsm": "xlsx"}
Progress = Callable[[str, str, int, int], None]  # (filename, stage, done, total)


@dataclass
class PackageResult:
    documents: dict[str, DocumentData]
    facts: list[Fact]
    model: ProjectModel


def parse_file(path: Path, ocr: OcrEngine | None = None, progress: Progress | None = None) -> DocumentData:
    kind = SUPPORTED.get(path.suffix.lower())
    if kind == "pdf":
        cb = (lambda d, t: progress(path.name, "parsing", d, t)) if progress else None
        return parse_pdf(path, ocr=ocr, progress=cb)
    if kind == "xlsx":
        return parse_xlsx(path)
    return DocumentData(filename=path.name, kind="unknown", error=f"unsupported file type {path.suffix}")


def process_document(doc: DocumentData, llm: LLMClient | None = None) -> list[Fact]:
    classify_document(doc, llm)
    return extract_document(doc, llm)


def package_files(package: Path | Iterable[Path]) -> list[Path]:
    if isinstance(package, Path) and package.is_dir():
        return sorted(p for p in package.iterdir() if p.suffix.lower() in SUPPORTED)
    return [Path(p) for p in package]  # type: ignore[union-attr]


def extract_package(
    package: Path | Iterable[Path],
    llm: LLMClient | None = None,
    ocr: OcrEngine | None = None,
    progress: Progress | None = None,
) -> PackageResult:
    docs: dict[str, DocumentData] = {}
    facts: list[Fact] = []
    for path in package_files(package):
        doc = parse_file(path, ocr, progress)
        docs[doc.filename] = doc
        if progress:
            progress(doc.filename, "extracting", 0, 1)
        facts += process_document(doc, llm)
    verify(facts, docs)
    return PackageResult(docs, facts, build_model(facts))


def review(
    result: PackageResult,
    llm: LLMClient | None = None,
    kb: dict[str, Any] | None = None,
    rules: list[Rule] | None = None,
) -> list[Finding]:
    """Run the rule engine over an extracted package. Returns core.engine.types.Finding objects."""
    from core.engine.context import PageRef, ReviewContext
    from core.engine.loader import load_rules
    from core.engine.runner import run_rules
    from core.kb import load_kb

    pages = [PageRef(d.filename, p.page_no, p.section) for d in result.documents.values() for p in d.pages]
    texts = {(d.filename, p.page_no): p.text for d in result.documents.values() for p in d.pages}
    ctx = ReviewContext(
        result.model,
        pages,
        kb if kb is not None else load_kb(),
        llm,
        page_text=lambda doc, page: texts.get((doc, page), ""),
    )
    return run_rules(ctx, rules if rules is not None else load_rules())


def review_package(package: Path | Iterable[Path], llm: LLMClient | None = None) -> list[dict[str, Any]]:
    """Extract + review; findings in the evaluation format (see eval/score.py)."""
    res = extract_package(package, llm)
    return [f.to_eval() for f in review(res, llm)]
