"""Runs the core pipeline for a project and persists the results.

Progress is written to `projects.progress` (polled by the SSE endpoint), so it works the same in
inline mode (background thread) and Celery mode (separate worker process).
"""

from __future__ import annotations

import logging
import time
import traceback
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app import models as M
from app.services.llm import get_llm
from app.services.review import run_checks
from core.extract.facts import Fact
from core.extract.verify import verify
from core.ingest.types import DocumentData
from core.llm import LLMClient, NullClient
from core.model.builder import build_model
from core.pipeline import parse_file, process_document

log = logging.getLogger(__name__)

TYPED_TABLES: dict[str, type] = {
    "segments": M.Segment,
    "curves": M.Curve,
    "grades": M.Grade,
    "structures": M.Structure,
    "junctions": M.Junction,
    "traffic_surveys": M.TrafficSurvey,
    "pavement_designs": M.PavementDesign,
    "boq_items": M.BoqItem,
    "cost_abstract": M.CostAbstract,
    "clearances": M.Clearance,
    "land_acquisition": M.LandAcquisition,
}
CHUNK_CHARS = 3000


class Progress:
    """Throttled writer of project.progress."""

    def __init__(self, Session: sessionmaker, project_id: uuid.UUID, docs: list[str]) -> None:
        self.Session, self.project_id = Session, project_id
        self.state: dict[str, Any] = {
            "stage": "queued",
            "docs": {d: {"stage": "queued", "done": 0, "total": 0} for d in docs},
        }
        self._last = 0.0

    def update(
        self,
        filename: str | None = None,
        stage: str | None = None,
        done: int = 0,
        total: int = 0,
        force: bool = False,
        **extra: Any,
    ) -> None:
        if filename:
            self.state["docs"][filename] = {"stage": stage, "done": done, "total": total}
        elif stage:
            self.state["stage"] = stage
        self.state.update(extra)
        now = time.monotonic()
        if force or now - self._last > 0.5:
            self._last = now
            with self.Session() as db:
                p = db.get(M.Project, self.project_id)
                if p:
                    p.progress = dict(self.state)
                    db.commit()


def _num(v: Any) -> Decimal | None:
    return Decimal(str(v)) if isinstance(v, int | float) and not isinstance(v, bool) else None


def _store_document(db: Session, row: M.Document, data: DocumentData) -> dict[int, uuid.UUID]:
    """Replace pages/sheets/chunks of a document. Returns page_no -> page id."""
    db.execute(
        delete(M.Chunk).where(M.Chunk.page_id.in_(select(M.Page.id).where(M.Page.document_id == row.id)))
    )
    db.execute(delete(M.Page).where(M.Page.document_id == row.id))
    db.execute(delete(M.Sheet).where(M.Sheet.document_id == row.id))
    ids: dict[int, uuid.UUID] = {}
    for p in data.pages:
        page = M.Page(
            document_id=row.id,
            page_no=p.page_no,
            section=p.section,
            section_confidence=p.section_conf,
            text=p.text,
            words=[[s.text, *[round(c, 1) for c in s.bbox]] for s in p.spans],
            is_ocr=p.is_ocr,
            ocr_confidence=p.ocr_conf,
            width=p.width,
            height=p.height,
            tables=[
                {"header": t.header, "rows": t.rows, "bbox": list(t.bbox), "source": t.source}
                for t in p.tables
            ],
        )
        db.add(page)
        db.flush()
        ids[p.page_no] = page.id
        # section-aware chunks for retrieval (embeddings are filled in by a later stage)
        text = p.text.strip()
        for k in range(0, len(text), CHUNK_CHARS):
            db.add(
                M.Chunk(
                    page_id=page.id,
                    section=p.section,
                    content=text[k : k + CHUNK_CHARS],
                    token_count=len(text[k : k + CHUNK_CHARS]) // 4,
                )
            )
    for sh in data.sheets:
        db.add(
            M.Sheet(
                document_id=row.id,
                name=sh.name,
                n_rows=len(sh.rows),
                n_cols=max((len(r) for r in sh.rows), default=0),
            )
        )
    row.page_count = len(data.pages) or None
    return ids


def _persist_facts(
    db: Session,
    project_id: uuid.UUID,
    facts: list[Fact],
    page_ids: dict[tuple[str, int], uuid.UUID],
    sheet_ids: dict[tuple[str, str], uuid.UUID],
) -> list[uuid.UUID]:
    # carry reviewer corrections over re-runs, matched on (key, entity)
    edits = {
        (f.key, f.entity_key): (f.edited_value, f.edited_by)
        for f in db.scalars(
            select(M.Fact).where(M.Fact.project_id == project_id, M.Fact.edited_value.is_not(None))
        )
    }
    db.execute(delete(M.Fact).where(M.Fact.project_id == project_id))
    ids: list[uuid.UUID] = []
    for seq, f in enumerate(facts):
        sheet_id = sheet_ids.get((f.doc, f.cell.split("!")[0])) if f.cell else None
        row = M.Fact(
            project_id=project_id,
            seq=seq,
            key=f.key,
            entity_type=f.entity_type,
            entity_key=f.entity,
            value_num=_num(f.value),
            value_text=None if _num(f.value) is not None else str(f.value),
            unit=f.unit,
            chainage_from=_num(f.chainage_from),
            chainage_to=_num(f.chainage_to),
            page_id=page_ids.get((f.doc, f.page)) if f.page else None,
            sheet_id=sheet_id,
            cell=f.cell.split("!", 1)[1] if f.cell else None,
            bbox=list(f.bbox) if f.bbox else None,
            source_text=f.quote,
            confidence=f.confidence,
            extractor=f.extractor,
            extractor_version=f.extractor_version,
            section=f.section,
            label=f.label,
            flags=list(f.flags),
        )
        if (f.key, f.entity) in edits:
            row.edited_value, row.edited_by = edits.pop((f.key, f.entity))
        db.add(row)
        db.flush()
        ids.append(row.id)
    return ids


def _persist_model(
    db: Session,
    project_id: uuid.UUID,
    records: dict[str, list[dict]],
    fact_ids: list[uuid.UUID],
    canonical: set[int],
) -> None:
    for cls in TYPED_TABLES.values():
        db.execute(delete(cls).where(cls.project_id == project_id))
    for table, rows in records.items():
        cls = TYPED_TABLES.get(table)
        if cls is None:
            continue
        cols = set(cls.__table__.columns.keys())
        for r in rows:
            data = {
                k: (
                    _num(v)
                    if isinstance(v, int | float)
                    and not isinstance(v, bool)
                    and k not in {"days", "design_life_yr"}
                    else v
                )
                for k, v in r.items()
                if k in cols
            }
            if table in {"structures", "junctions"} and data.get("type") is None:
                continue
            db.add(
                cls(project_id=project_id, fact_ids=[str(fact_ids[i]) for i in r.get("fact_idx", [])], **data)
            )
    for i in canonical:
        f = db.get(M.Fact, fact_ids[i])
        if f:
            f.is_canonical = True


def process_project(Session: sessionmaker, project_id: uuid.UUID, llm: LLMClient | None = None) -> None:
    llm = llm if llm is not None else get_llm()
    if isinstance(llm, NullClient):
        llm = None
    with Session() as db:
        project = db.get(M.Project, project_id)
        if project is None:
            return
        docs = list(
            db.scalars(
                select(M.Document).where(M.Document.project_id == project_id).order_by(M.Document.filename)
            )
        )
        project.status = "processing"
        db.commit()
    progress = Progress(Session, project_id, [d.filename for d in docs])
    progress.update(stage="parsing", force=True)

    parsed: dict[str, DocumentData] = {}
    facts: list[Fact] = []
    page_ids: dict[tuple[str, int], uuid.UUID] = {}
    sheet_ids: dict[tuple[str, str], uuid.UUID] = {}
    failures = 0
    for doc_row in docs:
        name = doc_row.filename
        try:
            path = Path(doc_row.storage_path or "")
            data = parse_file(path, progress=lambda f, st, d, t, n=name: progress.update(n, st, d, t))
            if data.error:
                raise RuntimeError(data.error)
            progress.update(name, "classifying+extracting", 0, 1, force=True)
            doc_facts = process_document(data, llm)
            for f in doc_facts:
                f.doc = name
            data.filename = name
            with Session() as db:
                row = db.get(M.Document, doc_row.id)
                assert row is not None
                ids = _store_document(db, row, data)
                row.status, row.error = "processed", None
                db.commit()
                for page_no, pid in ids.items():
                    page_ids[(name, page_no)] = pid
                for sh in db.scalars(select(M.Sheet).where(M.Sheet.document_id == row.id)):
                    sheet_ids[(name, sh.name)] = sh.id
            parsed[name] = data
            facts += doc_facts
            progress.update(name, "done", 1, 1, force=True)
        except Exception as exc:  # noqa: BLE001 - one bad file must not stop the project
            failures += 1
            log.warning("document %s failed: %s", name, traceback.format_exc())
            with Session() as db:
                row = db.get(M.Document, doc_row.id)
                if row:
                    row.status, row.error = "failed", str(exc)[:1000]
                    db.commit()
            progress.update(name, "failed", 0, 0, force=True)

    progress.update(stage="building model", force=True)
    verify(facts, parsed)
    model = build_model(facts)
    canonical = model.canonical_indices()
    with Session() as db:
        fact_ids = _persist_facts(db, project_id, facts, page_ids, sheet_ids)
        _persist_model(db, project_id, model.records(), fact_ids, canonical)
        db.add(
            M.AuditLog(
                project_id=project_id,
                action="pipeline.extract",
                payload={"facts": len(facts), "documents": len(docs), "failed": failures},
            )
        )
        db.commit()

    summary: dict[str, Any] = {}
    if failures < len(docs):
        progress.update(stage="running checks", force=True)
        with Session() as db:
            summary = run_checks(db, project_id, llm)
    with Session() as db:
        project = db.get(M.Project, project_id)
        assert project is not None
        project.status = "reviewed" if failures < len(docs) else "failed"
        db.commit()
    progress.update(
        stage="done", force=True, facts=len(facts), failed=failures, findings=summary.get("findings", 0)
    )
