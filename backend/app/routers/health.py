import os

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("select 1"))
    dialect = db.get_bind().dialect.name
    out: dict[str, object] = {"status": "ok", "db": dialect}
    if os.environ.get("VERCEL") and dialect == "sqlite":
        out["ephemeral"] = True
    return out
