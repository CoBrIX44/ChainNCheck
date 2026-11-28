import asyncio
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.config import get_settings
from app.db import get_db
from app.deps import project_for_member, require_roles
from app.models import AuditLog, Document, Project, User
from app.schemas import ProjectStatus
from app.services.pipeline import process_project

router = APIRouter(tags=["processing"])
TERMINAL = {"reviewed", "extracted", "failed", "uploaded", "draft"}


def _run_inline(Session, project_id: uuid.UUID) -> None:  # noqa: N803
    process_project(Session, project_id)


@router.post(
    "/projects/{project_id}/process", response_model=ProjectStatus, status_code=status.HTTP_202_ACCEPTED
)
def start_processing(
    background: BackgroundTasks,
    project: Project = Depends(project_for_member),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer", "consultant")),
) -> ProjectStatus:
    if project.status in ("queued", "processing"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Already processing")
    if db.scalar(select(Document.id).where(Document.project_id == project.id).limit(1)) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload documents first")
    project.status, project.progress = "queued", {"stage": "queued"}
    db.add(AuditLog(project_id=project.id, user_id=user.id, action="pipeline.start"))
    db.commit()
    if get_settings().pipeline_mode == "celery":
        from workers.tasks import process_project_task

        process_project_task.delay(str(project.id))
    else:
        background.add_task(_run_inline, _session_factory_for(db), project.id)
    return ProjectStatus(status=project.status, progress=project.progress)


def _session_factory_for(db: Session):
    """Use the same engine as the request session (lets tests run the pipeline on their DB)."""
    from sqlalchemy.orm import sessionmaker

    return sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)


@router.get("/projects/{project_id}/status", response_model=ProjectStatus)
def get_status(project: Project = Depends(project_for_member)) -> ProjectStatus:
    return ProjectStatus(status=project.status, progress=project.progress)


@router.get("/projects/{project_id}/events")
async def stream_events(project: Project = Depends(project_for_member), db: Session = Depends(get_db)):
    """Server-sent events: one `progress` event per change, ends after a terminal status."""
    project_id = project.id
    factory = _session_factory_for(db)

    async def gen():
        last = None
        for _ in range(60 * 60):  # hard stop after ~1 h
            with factory() as s:
                p = s.get(Project, project_id)
                snap = {"status": p.status, "progress": p.progress} if p else {"status": "deleted"}
            if snap != last:
                last = snap
                yield {"event": "progress", "data": json.dumps(snap)}
            if snap["status"] in TERMINAL or snap["status"] == "deleted":
                yield {"event": "end", "data": json.dumps(snap)}
                return
            await asyncio.sleep(1)

    return EventSourceResponse(gen())
