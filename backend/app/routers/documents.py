import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user, project_for_member, require_roles
from app.models import AuditLog, Document, Page, Project, ProjectMember, User
from app.schemas import DocumentOut, PageOut
from app.services.storage import TooLarge, page_image_path, save_stream
from core.ingest.pdf import render_page_png
from core.pipeline import SUPPORTED

router = APIRouter(tags=["documents"])

MIME = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@router.post(
    "/projects/{project_id}/documents", response_model=list[DocumentOut], status_code=status.HTTP_201_CREATED
)
def upload_documents(
    files: list[UploadFile],
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer", "consultant")),
) -> list[Document]:
    if project.status == "processing":
        raise HTTPException(status.HTTP_409_CONFLICT, "Project is being processed")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    out: list[Document] = []
    for f in files:
        name = Path(f.filename or "upload").name
        suffix = Path(name).suffix.lower()
        kind = SUPPORTED.get(suffix)
        if kind is None:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"{name}: only PDF and XLSX are supported"
            )
        try:
            path, sha, _ = save_stream(project.id, f.file, suffix, max_bytes)
        except TooLarge as exc:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"{name}: {exc}") from exc
        existing = db.scalar(
            select(Document).where(Document.project_id == project.id, Document.sha256 == sha)
        )
        if existing:
            out.append(existing)
            continue
        doc = Document(
            project_id=project.id,
            filename=name,
            sha256=sha,
            mime=MIME[kind],
            kind=kind,
            storage_path=str(path),
            status="uploaded",
        )
        db.add(doc)
        db.flush()
        db.add(
            AuditLog(
                project_id=project.id,
                user_id=user.id,
                action="document.upload",
                target=str(doc.id),
                payload={"filename": name, "sha256": sha},
            )
        )
        out.append(doc)
    project.status = "uploaded" if project.status in ("draft", "uploaded") else project.status
    db.commit()
    return out


@router.get("/projects/{project_id}/documents", response_model=list[DocumentOut])
def list_documents(project: Project = Depends(project_for_member), db: Session = Depends(get_db)):
    return list(
        db.scalars(select(Document).where(Document.project_id == project.id).order_by(Document.filename))
    )


def _document_for_user(document_id: uuid.UUID, db: Session, user: User) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if (
        user.role != "admin"
        and db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == doc.project_id, ProjectMember.user_id == user.id
            )
        )
        is None
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


@router.get("/documents/{document_id}/pages/{page_no}", response_model=PageOut)
def get_page(
    document_id: uuid.UUID,
    page_no: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PageOut:
    _document_for_user(document_id, db, user)
    page = db.scalar(select(Page).where(Page.document_id == document_id, Page.page_no == page_no))
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found (document not processed yet?)")
    prefix = request.scope.get("root_path", "").rstrip("/")
    return PageOut(
        document_id=document_id,
        page_no=page_no,
        section=page.section,
        section_confidence=page.section_confidence,
        is_ocr=page.is_ocr,
        ocr_confidence=page.ocr_confidence,
        width=page.width,
        height=page.height,
        text=page.text,
        words=page.words,
        tables=page.tables,
        image_url=f"{prefix}/documents/{document_id}/pages/{page_no}/image",
    )


@router.get("/documents/{document_id}/pages/{page_no}/image")
def get_page_image(
    document_id: uuid.UUID, page_no: int, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> Response:
    doc = _document_for_user(document_id, db, user)
    if doc.kind != "pdf" or not doc.storage_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No page images for this document")
    if doc.page_count is not None and not 1 <= page_no <= doc.page_count:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page out of range")
    src = Path(doc.storage_path)
    cached = page_image_path(src, page_no)
    if not cached.exists():
        try:
            cached.write_bytes(render_page_png(src, page_no))
        except (IndexError, ValueError) as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Page out of range") from exc
    return Response(
        cached.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )


@router.get("/documents/{document_id}/sheets/{sheet}")
def get_sheet_window(
    document_id: uuid.UUID,
    sheet: str,
    cell: str | None = None,
    radius: int = 6,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Rows of a workbook sheet around `cell` (for showing BOQ evidence in context)."""
    import openpyxl
    from openpyxl.utils.cell import coordinate_from_string

    doc = _document_for_user(document_id, db, user)
    if doc.kind != "xlsx" or not doc.storage_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not a workbook")
    wb = openpyxl.load_workbook(doc.storage_path, data_only=True, read_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sheet not found")
        ws = wb[sheet]
        center = 1
        if cell:
            try:
                center = coordinate_from_string(cell)[1]
            except ValueError as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bad cell reference") from exc
        radius = max(1, min(radius, 50))
        lo = max(1, center - radius)
        rows = []
        for r in ws.iter_rows(min_row=lo, max_row=center + radius):
            cells = [{"ref": c.coordinate, "value": c.value} for c in r if hasattr(c, "coordinate")]
            if cells:
                rows.append({"row": next(c.row for c in r if hasattr(c, "row")), "cells": cells})
        header = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1), [])]
        return {"sheet": sheet, "cell": cell, "header": header, "rows": rows, "sheets": wb.sheetnames}
    finally:
        wb.close()
