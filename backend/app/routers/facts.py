import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import project_for_member, require_roles
from app.models import AuditLog, Document, Fact, Page, Project, ProjectMember, Sheet, User
from app.schemas import FactEdit, FactOut
from app.services.llm import get_llm
from app.services.review import _text_value, run_checks

router = APIRouter(tags=["facts"])


def _out(f: Fact, page: Page | None, doc: Document | None, sheet: Sheet | None) -> FactOut:
    return FactOut(
        id=f.id,
        key=f.key,
        entity=f.entity_key,
        value=float(f.value_num) if f.value_num is not None else _text_value(f.value_text),
        edited_value=(f.edited_value or {}).get("value"),
        unit=f.unit,
        chainage_from=float(f.chainage_from) if f.chainage_from is not None else None,
        chainage_to=float(f.chainage_to) if f.chainage_to is not None else None,
        document_id=doc.id if doc else None,
        filename=doc.filename if doc else None,
        page_no=page.page_no if page else None,
        sheet=sheet.name if sheet else None,
        cell=f.cell,
        bbox=f.bbox,
        quote=f.source_text,
        section=f.section,
        label=f.label,
        confidence=f.confidence,
        extractor=f.extractor,
        flags=f.flags or [],
        is_canonical=f.is_canonical,
    )


@router.get("/projects/{project_id}/facts", response_model=list[FactOut])
def list_facts(
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    key: str | None = Query(None, description="exact key, or prefix ending in '.' (e.g. 'structure.')"),
    entity: str | None = None,
    canonical_only: bool = False,
    flagged_only: bool = False,
    limit: int = Query(500, le=5000),
    offset: int = 0,
) -> list[FactOut]:
    q = (
        select(Fact, Page, Document, Sheet)
        .outerjoin(Page, Fact.page_id == Page.id)
        .outerjoin(Sheet, Fact.sheet_id == Sheet.id)
        .outerjoin(Document, (Document.id == Page.document_id) | (Document.id == Sheet.document_id))
        .where(Fact.project_id == project.id)
    )
    if key:
        q = q.where(Fact.key.startswith(key)) if key.endswith(".") else q.where(Fact.key == key)
    if entity:
        q = q.where(Fact.entity_key == entity)
    if canonical_only:
        q = q.where(Fact.is_canonical.is_(True))
    rows = db.execute(q.order_by(Fact.key, Fact.entity_key).offset(offset).limit(limit)).all()
    out = [_out(f, p, d, s) for f, p, d, s in rows]
    if flagged_only:
        out = [f for f in out if f.flags]
    return out


@router.patch("/facts/{fact_id}", response_model=FactOut)
def edit_fact(
    fact_id: uuid.UUID,
    body: FactEdit,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
) -> FactOut:
    """Reviewer correction. The extracted value is kept; the edit is stored beside it and audited."""
    f = db.get(Fact, fact_id)
    if f is None or (
        user.role != "admin"
        and db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == f.project_id, ProjectMember.user_id == user.id
            )
        )
        is None
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fact not found")
    before = f.edited_value
    f.edited_value, f.edited_by = {"value": body.value, "reason": body.reason}, user.id
    db.add(
        AuditLog(
            project_id=f.project_id,
            user_id=user.id,
            action="fact.edit",
            target=str(f.id),
            payload={"key": f.key, "entity": f.entity_key, "before": before, "after": f.edited_value},
        )
    )
    db.commit()
    # T-213: a corrected fact can create or resolve findings -> re-run the (fast, deterministic) checks
    project = db.get(Project, f.project_id)
    if project is not None and project.status not in ("queued", "processing"):
        run_checks(db, f.project_id, get_llm(), user.id)
    page = db.get(Page, f.page_id) if f.page_id else None
    sheet = db.get(Sheet, f.sheet_id) if f.sheet_id else None
    doc_id = page.document_id if page else sheet.document_id if sheet else None
    return _out(f, page, db.get(Document, doc_id) if doc_id else None, sheet)
