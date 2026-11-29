"""Project overview (chainage strip, completeness, cost, review status) and Ask-the-DPR."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as M
from app.db import get_db
from app.deps import project_for_member
from app.schemas import AskOut, OverviewOut
from app.services.llm import get_llm
from app.services.review import build_context
from core.checks.util import where
from core.extract.facts import Fact
from core.llm import NullClient
from core.overview import overview
from core.qa import ask

router = APIRouter(tags=["insights"])


def _doc_ids(db: Session, project_id) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {
        fn: str(i)
        for fn, i in db.execute(
            select(M.Document.filename, M.Document.id).where(M.Document.project_id == project_id)
        )
    }


@router.get("/projects/{project_id}/overview", response_model=OverviewOut)
def project_overview(
    project: M.Project = Depends(project_for_member), db: Session = Depends(get_db)
) -> dict[str, Any]:
    ctx, _ = build_context(db, project.id, None)
    data = overview(ctx)
    findings = list(
        db.scalars(select(M.Finding).where(M.Finding.project_id == project.id, M.Finding.severity != "info"))
    )
    data["pins"] = [
        {
            "id": str(f.id),
            "rule_id": f.rule_id,
            "severity": f.severity,
            "status": f.status,
            "title": f.title,
            "message": f.message,
            "chainage_from": float(f.chainage_from),
            "chainage_to": float(f.chainage_to) if f.chainage_to is not None else float(f.chainage_from),
        }
        for f in findings
        if f.chainage_from is not None and f.status != "rejected"
    ]
    open_ = [f for f in findings if f.status in ("open", "edited")]
    decided = [f for f in findings if f.status in ("accepted", "rejected", "edited")]
    blocking = [f for f in open_ if f.severity in ("critical", "major")]
    comp = data["completeness"]
    data["review"] = {
        "total": len(findings),
        "decided": len(decided),
        "open_critical": sum(1 for f in open_ if f.severity == "critical"),
        "open_major": sum(1 for f in open_ if f.severity == "major"),
        "accepted_critical": sum(1 for f in findings if f.status == "accepted" and f.severity == "critical"),
        # indicative only — the decision is the approver's
        "readiness": "ready"
        if not blocking
        and not any(f.status == "accepted" and f.severity == "critical" for f in findings)
        and comp["score"] == 1
        else "not_ready",
    }
    return data


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def _fact_out(f: Fact, docs: dict[str, str]) -> dict[str, Any]:
    return {
        "key": f.key,
        "entity": f.entity,
        "value": f.value,
        "unit": f.unit,
        "where": where(f),
        "document_id": docs.get(f.doc),
        "filename": f.doc,
        "page_no": f.page,
        "sheet": f.cell.split("!")[0] if f.cell else None,
        "cell": f.cell.split("!", 1)[1] if f.cell else None,
        "bbox": list(f.bbox) if f.bbox else None,
        "quote": f.quote,
    }


@router.post("/projects/{project_id}/ask", response_model=AskOut)
def ask_dpr(
    body: AskIn, project: M.Project = Depends(project_for_member), db: Session = Depends(get_db)
) -> dict:
    llm = get_llm()
    llm = None if isinstance(llm, NullClient) else llm
    ctx, _ = build_context(db, project.id, None)
    pages = [
        (fn, no, sec, text or "")
        for fn, no, sec, text in db.execute(
            select(M.Document.filename, M.Page.page_no, M.Page.section, M.Page.text)
            .join(M.Page, M.Page.document_id == M.Document.id)
            .where(M.Document.project_id == project.id)
        )
    ]
    res = ask(body.question, pages, ctx.model.facts, ctx.model.canonical_indices(), llm)
    docs = _doc_ids(db, project.id)
    res["facts"] = [_fact_out(f, docs) for f in res["facts"]]
    for p in res["passages"] + res["citations"]:
        p["document_id"] = docs.get(p["doc"])
    res["llm"] = llm is not None
    return res
