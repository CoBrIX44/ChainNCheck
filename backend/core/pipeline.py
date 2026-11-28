"""End-to-end package processing used by the worker and by the evaluation harness.

Phase 1 provides ingestion + extraction (`extract_package`). Phase 2 adds `review_package`
(checks → findings), which eval/run.py picks up automatically.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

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
