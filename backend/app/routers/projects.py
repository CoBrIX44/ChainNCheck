from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, project_for_member, require_roles
from app.models import AuditLog, Project, ProjectMember, User
from app.schemas import ProjectIn, ProjectOut

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer", "consultant")),
) -> Project:
    project = Project(**body.model_dump(), created_by=user.id)
    project.members.append(ProjectMember(user_id=user.id, role=user.role))
    db.add(project)
    db.flush()
    db.add(AuditLog(project_id=project.id, user_id=user.id, action="project.create"))
    db.commit()
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Project).order_by(Project.created_at.desc())
    if user.role != "admin":
        q = q.join(ProjectMember).where(ProjectMember.user_id == user.id)
    return list(db.scalars(q))


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project: Project = Depends(project_for_member)) -> Project:
    return project
