"""Run the rule engine for a project from the database, and persist findings.

Facts are read from the DB with reviewer corrections applied, so editing a fact and re-running
checks reflects the correction. Reviewer decisions survive re-runs:
  * finding fires again           -> content refreshed, status/comment kept
  * finding no longer fires        -> deleted if still 'open', else marked 'stale'
  * manual findings                -> never touched
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models as M
from app.services.rules import effective_rules
from core.engine.context import PageRef, ReviewContext
from core.engine.loader import rules_hash
from core.engine.runner import run_rules
from core.engine.types import Evidence, Finding, Rule
from core.extract.facts import Fact
from core.kb import load_kb
from core.llm import LLMClient, NullClient
from core.model.builder import build_model

DECIDED = {"accepted", "rejected", "edited"}


def _f(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


def _text_value(v: str | None) -> Any:
    """Booleans are persisted as text ("True"/"False"); restore them, or "False" would be truthy."""
    return {"True": True, "False": False}.get(v, v) if v is not None else None


def load_facts(db: Session, project_id: uuid.UUID) -> tuple[list[Fact], dict[int, uuid.UUID]]:
    """Core Facts from DB rows (edited values applied). Returns facts and id(fact) -> fact row id."""
    rows = db.execute(
        select(M.Fact, M.Page.page_no, M.Sheet.name, M.Document.filename)
        .outerjoin(M.Page, M.Fact.page_id == M.Page.id)
        .outerjoin(M.Sheet, M.Fact.sheet_id == M.Sheet.id)
        .outerjoin(M.Document, (M.Document.id == M.Page.document_id) | (M.Document.id == M.Sheet.document_id))
        .where(M.Fact.project_id == project_id)
        .order_by(M.Fact.seq, M.Fact.id)  # extraction order -> same model as the pipeline
    ).all()
    facts: list[Fact] = []
    ids: dict[int, uuid.UUID] = {}
    for r, page_no, sheet, filename in rows:
        value: Any = _f(r.value_num) if r.value_num is not None else _text_value(r.value_text)
        flags = list(r.flags or [])
        if r.edited_value and "value" in r.edited_value:
            value = r.edited_value["value"]
            flags = [f for f in flags if f not in ("quote_not_on_page", "value_not_in_quote", "out_of_range")]
        f = Fact(
            key=r.key,
            value=value,
            doc=filename or "?",
            page=page_no,
            cell=f"{sheet}!{r.cell}" if sheet and r.cell else None,
            bbox=tuple(r.bbox) if r.bbox else None,
            quote=r.source_text or "",
            unit=r.unit,  # type: ignore[arg-type]
            entity=r.entity_key,
            section=r.section,
            chainage_from=_f(r.chainage_from),
            chainage_to=_f(r.chainage_to),
            confidence=1.0 if r.edited_value else r.confidence,
            extractor=r.extractor,
            extractor_version=r.extractor_version,
            flags=flags,
            label=r.label,
        )
        facts.append(f)
        ids[id(f)] = r.id
    return facts, ids


def build_context(
    db: Session, project_id: uuid.UUID, llm: LLMClient | None
) -> tuple[ReviewContext, dict[int, uuid.UUID]]:
    facts, ids = load_facts(db, project_id)
    pages = [
        PageRef(fn, no, sec)
        for fn, no, sec in db.execute(
            select(M.Document.filename, M.Page.page_no, M.Page.section)
            .join(M.Page, M.Page.document_id == M.Document.id)
            .where(M.Document.project_id == project_id)
            .order_by(M.Document.filename, M.Page.page_no)
        )
    ]
    cache: dict[tuple[str, int], str] = {}

    def page_text(doc: str, page: int) -> str:
        if (doc, page) not in cache:
            cache[(doc, page)] = (
                db.scalar(
                    select(M.Page.text)
                    .join(M.Document, M.Page.document_id == M.Document.id)
                    .where(
                        M.Document.project_id == project_id,
                        M.Document.filename == doc,
                        M.Page.page_no == page,
                    )
                )
                or ""
            )
        return cache[(doc, page)]

    llm = None if isinstance(llm, NullClient) else llm
    return ReviewContext(build_model(facts), pages, load_kb(), llm, page_text), ids


def sync_rules(db: Session, rules: list[Rule]) -> None:
    have = {(r.id, r.version) for r in db.scalars(select(M.Rule))}
    for r in rules:
        if (r.id, r.version) not in have:
            db.add(
                M.Rule(
                    id=r.id,
                    version=r.version,
                    category=r.category,
                    severity=r.severity,
                    definition={
                        k: getattr(r, k)
                        for k in ("title", "check", "message", "comment", "reference", "params")
                    },
                    enabled=r.enabled,
                    verify=r.verify,
                )
            )


def _evidence_rows(
    db: Session,
    project_id: uuid.UUID,
    ev: list[Evidence],
    fact_ids: dict[int, uuid.UUID],
    locs: dict[tuple[str, Any], uuid.UUID],
) -> list[dict[str, Any]]:
    out = []
    for e in ev:
        page_id = locs.get((e.doc or "", e.page)) if e.page else None
        sheet_id = locs.get((e.doc or "", e.cell.split("!")[0])) if e.cell else None
        doc_only = locs.get((e.doc or "", None)) if not page_id and not sheet_id else None
        out.append(
            {
                "fact_id": fact_ids.get(id(e.fact)) if e.fact is not None else None,
                "page_id": page_id or (doc_only if e.page is None and e.cell is None else None),
                "sheet_id": sheet_id,
                "cell": e.cell.split("!", 1)[1] if e.cell and "!" in e.cell else e.cell,
                "bbox": list(e.bbox) if e.bbox else None,
                "quote": e.quote or None,
                "role": e.role,
            }
        )
    return out


def _locations(db: Session, project_id: uuid.UUID) -> dict[tuple[str, Any], uuid.UUID]:
    locs: dict[tuple[str, Any], uuid.UUID] = {}
    for fn, pid, no in db.execute(
        select(M.Document.filename, M.Page.id, M.Page.page_no)
        .join(M.Page, M.Page.document_id == M.Document.id)
        .where(M.Document.project_id == project_id)
    ):
        locs[(fn, no)] = pid
        if no == 1:
            locs[(fn, None)] = pid  # "the document" -> its first page
    for fn, sid, name in db.execute(
        select(M.Document.filename, M.Sheet.id, M.Sheet.name)
        .join(M.Sheet, M.Sheet.document_id == M.Document.id)
        .where(M.Document.project_id == project_id)
    ):
        locs[(fn, name)] = sid
    return locs


def run_checks(
    db: Session, project_id: uuid.UUID, llm: LLMClient | None = None, user_id: uuid.UUID | None = None
) -> dict[str, Any]:
    rules = effective_rules(db)
    sync_rules(db, rules)
    run = M.CheckRun(
        project_id=project_id,
        started_at=datetime.now(UTC),
        rules_version_hash=rules_hash(rules),
        model_versions={
            "llm": getattr(llm, "name", None) if llm and not isinstance(llm, NullClient) else None
        },
        status="running",
    )
    db.add(run)
    db.flush()
    ctx, fact_ids = build_context(db, project_id, llm)
    findings: list[Finding] = run_rules(ctx, rules)
    locs = _locations(db, project_id)

    existing = {
        f.dedupe_key: f
        for f in db.scalars(
            select(M.Finding).where(M.Finding.project_id == project_id, M.Finding.origin != "manual")
        )
    }
    produced: set[str] = set()
    counts = {"new": 0, "updated": 0, "removed": 0, "stale": 0}
    for f in findings:
        produced.add(f.dedupe_key)
        row = existing.get(f.dedupe_key)
        fields = dict(
            check_run_id=run.id,
            rule_id=f.rule_id,
            rule_version=f.rule_version,
            severity=f.severity,
            category=f.category,
            title=f.title,
            message=f.message,
            suggested_comment=f.suggested_comment,
            chainage_from=f.chainage_from,
            chainage_to=f.chainage_to,
            computed=f.computed,
            confidence=f.confidence,
            origin=f.origin,
            reference=f.reference,
            verify=f.verify,
        )
        if row is None:
            row = M.Finding(project_id=project_id, dedupe_key=f.dedupe_key, status="open", **fields)
            db.add(row)
            db.flush()
            counts["new"] += 1
        else:
            for k, v in fields.items():
                setattr(row, k, v)
            if row.status == "stale":
                row.status = "open"
            db.execute(delete(M.FindingEvidence).where(M.FindingEvidence.finding_id == row.id))
            counts["updated"] += 1
        for e in _evidence_rows(db, project_id, f.evidence, fact_ids, locs):
            db.add(M.FindingEvidence(finding_id=row.id, **e))
    for key, row in existing.items():
        if key in produced:
            continue
        if row.status == "stale":
            continue  # already stale from an earlier run: keep it and its decision history
        if row.status in DECIDED:
            row.status = "stale"
            counts["stale"] += 1
        else:
            db.execute(delete(M.FindingEvidence).where(M.FindingEvidence.finding_id == row.id))
            db.execute(delete(M.FindingEvent).where(M.FindingEvent.finding_id == row.id))
            db.delete(row)
            counts["removed"] += 1
    run.finished_at, run.status = datetime.now(UTC), "done"
    db.add(
        M.AuditLog(
            project_id=project_id,
            user_id=user_id,
            action="checks.run",
            payload={"rules": len(rules), "findings": len(findings), **counts},
        )
    )
    db.commit()
    return {"check_run_id": str(run.id), "findings": len(findings), **counts}
