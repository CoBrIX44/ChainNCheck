import uuid

from app.db import SessionLocal
from app.services.pipeline import process_project
from workers.celery_app import celery


@celery.task(name="process_project", acks_late=True)
def process_project_task(project_id: str) -> str:
    process_project(SessionLocal, uuid.UUID(project_id))
    return project_id
