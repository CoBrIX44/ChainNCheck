import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, project_for_member, require_roles
from app.models import (
    AuditLog,
    Document,
    Finding,
    FindingEvent,
    FindingEvidence,
    Page,
    Project,
    ProjectMember,
    Sheet,
    User,
)
from app.schemas import (
    EvidenceOut,
    FindingOut,
    FindingSummary,
    FindingUpdate,
    ManualFindingIn,
    RuleOut,
)
from app.services.export import matrix_rows, to_pdf, to_xlsx
from app.services.llm import get_llm
from app.services.review import run_checks
from core.engine.loader import load_rules

router = APIRouter(tags=["findings"])
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SEV_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def _evidence(db: Session, finding_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[EvidenceOut]]:
    rows = db.execute(
        select(FindingEvidence, Page.page_no, Sheet.name, Document.id, Document.filename)
        .outerjoin(Page, FindingEvidence.page_id == Page.id)
        .outerjoin(Sheet, FindingEvidence.sheet_id == Sheet.id)
        .outerjoin(Document, (Document.id == Page.document_id) | (Document.id == Sheet.document_id))
        .where(FindingEvidence.finding_id.in_(finding_ids))
    ).all()
    out: dict[uuid.UUID, list[EvidenceOut]] = {}
    for e, page_no, sheet, doc_id, filename in rows:
        out.setdefault(e.finding_id, []).append(
            EvidenceOut(
                document_id=doc_id,
                filename=filename,
                page_no=page_no,
                sheet=sheet,
                cell=e.cell,
                bbox=e.bbox,
                quote=e.quote,
                role=e.role,
                fact_id=e.fact_id,
            )
        )
    return out


def _out(f: Finding, ev: list[EvidenceOut]) -> FindingOut:
    return FindingOut(
        id=f.id,
        rule_id=f.rule_id,
        category=f.category,
        severity=f.severity,
        status=f.status,  # type: ignore[arg-type]
        title=f.title,
        message=f.message,
        suggested_comment=f.suggested_comment,
        final_comment=f.final_comment,
        chainage_from=float(f.chainage_from) if f.chainage_from is not None else None,
        chainage_to=float(f.chainage_to) if f.chainage_to is not None else None,
        computed=f.computed,
        confidence=f.confidence,
        origin=f.origin,
        reference=f.reference,
        verify=f.verify,
        evidence=ev,
    )


@router.get("/projects/{project_id}/findings", response_model=list[FindingOut])
def list_findings(
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    severity: list[str] | None = Query(None),
    category: list[str] | None = Query(None),
    status_: list[str] | None = Query(None, alias="status"),
    rule_id: str | None = None,
    include_info: bool = False,
) -> list[FindingOut]:
    q = select(Finding).where(Finding.project_id == project.id)
    if severity:
        q = q.where(Finding.severity.in_(severity))
    elif not include_info:
        q = q.where(Finding.severity != "info")
    if category:
        q = q.where(Finding.category.in_(category))
    if status_:
        q = q.where(Finding.status.in_(status_))
    if rule_id:
        q = q.where(Finding.rule_id == rule_id)
    rows = list(db.scalars(q))
    rows.sort(key=lambda f: (SEV_ORDER.get(f.severity, 9), f.rule_id or "", float(f.chainage_from or 0)))
    ev = _evidence(db, [f.id for f in rows])
    return [_out(f, ev.get(f.id, [])) for f in rows]


@router.get("/projects/{project_id}/findings/summary", response_model=FindingSummary)
def findings_summary(project: Project = Depends(project_for_member), db: Session = Depends(get_db)):
    rows = list(
        db.scalars(select(Finding).where(Finding.project_id == project.id, Finding.severity != "info"))
    )
    return FindingSummary(
        total=len(rows),
        by_severity=dict(Counter(f.severity for f in rows)),
        by_category=dict(Counter(f.category for f in rows)),
        by_status=dict(Counter(f.status for f in rows)),
        open_blocking=sum(1 for f in rows if f.status == "open" and f.severity in ("critical", "major")),
    )


def _finding_for_user(db: Session, finding_id: uuid.UUID, user: User) -> Finding:
    f = db.get(Finding, finding_id)
    if f is None or (
        user.role != "admin"
        and db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == f.project_id, ProjectMember.user_id == user.id
            )
        )
        is None
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Finding not found")
    return f


@router.patch("/findings/{finding_id}", response_model=FindingOut)
def update_finding(
    finding_id: uuid.UUID,
    body: FindingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
) -> FindingOut:
    f = _finding_for_user(db, finding_id, user)
    if body.status == "rejected" and not (body.reason and body.reason.strip()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A reason is required to reject a finding")
    before = {"status": f.status, "final_comment": f.final_comment}
    if body.final_comment is not None:
        f.final_comment = body.final_comment
        if body.status is None and f.status == "open":
            f.status = "edited"
    if body.status is not None:
        f.status = body.status
    after = {"status": f.status, "final_comment": f.final_comment}
    action = body.status or "edit"
    db.add(
        FindingEvent(
            finding_id=f.id, user_id=user.id, action=action, reason=body.reason, before=before, after=after
        )
    )
    db.add(
        AuditLog(
            project_id=f.project_id,
            user_id=user.id,
            action=f"finding.{action}",
            target=str(f.id),
            payload={"rule_id": f.rule_id, "before": before, "after": after, "reason": body.reason},
        )
    )
    db.commit()
    return _out(f, _evidence(db, [f.id]).get(f.id, []))


@router.post(
    "/projects/{project_id}/findings", response_model=FindingOut, status_code=status.HTTP_201_CREATED
)
def create_manual_finding(
    body: ManualFindingIn,
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
) -> FindingOut:
    page_id = None
    if body.document_id is not None:
        doc = db.get(Document, body.document_id)
        if doc is None or doc.project_id != project.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found in this project")
        if body.page_no is not None:
            page_id = db.scalar(
                select(Page.id).where(Page.document_id == doc.id, Page.page_no == body.page_no)
            )
            if page_id is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found")
    f = Finding(
        project_id=project.id,
        rule_id=None,
        severity=body.severity,
        category=body.category,
        title=body.title,
        message=body.message,
        suggested_comment=body.message,
        final_comment=body.message,
        chainage_from=body.chainage_from,
        chainage_to=body.chainage_to,
        origin="manual",
        status="accepted",
        confidence=1.0,
        dedupe_key=f"manual:{uuid.uuid4()}",
    )
    db.add(f)
    db.flush()
    if page_id is not None:
        db.add(
            FindingEvidence(
                finding_id=f.id, page_id=page_id, bbox=body.bbox, quote=body.quote, role="reported"
            )
        )
    db.add(FindingEvent(finding_id=f.id, user_id=user.id, action="create_manual"))
    db.add(AuditLog(project_id=project.id, user_id=user.id, action="finding.manual", target=str(f.id)))
    db.commit()
    return _out(f, _evidence(db, [f.id]).get(f.id, []))


@router.post("/projects/{project_id}/checks")
def rerun_checks(
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer", "consultant")),
) -> dict:
    if project.status in ("queued", "processing"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Project is being processed")
    return run_checks(db, project.id, get_llm(), user.id)


@router.get("/rules", response_model=list[RuleOut])
def list_rules(user: User = Depends(current_user)) -> list[RuleOut]:
    return [
        RuleOut(
            id=r.id,
            title=r.title,
            category=r.category,
            severity=r.severity,
            reference=r.reference,
            verify=r.verify,
            enabled=r.enabled,
        )
        for r in load_rules()
    ]


@router.get("/projects/{project_id}/export")
def export_comment_matrix(
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    fmt: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
    include_open: bool = False,
) -> Response:
    """Comment matrix of accepted/edited (and manual) findings; `include_open` adds open findings."""
    statuses = ("accepted", "edited", "open") if include_open else ("accepted", "edited")
    rows = matrix_rows(db, project.id, statuses)
    safe = "".join(ch if ch.isalnum() else "_" for ch in project.name)[:60] or "project"
    if fmt == "pdf":
        data, mime = to_pdf(project, rows), "application/pdf"
    else:
        data, mime = to_xlsx(project, rows), XLSX_MIME
    return Response(
        data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="comment_matrix_{safe}.{fmt}"'},
    )
