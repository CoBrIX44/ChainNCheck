import os
import threading
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings, normalize_database_url

_SCHEMA_LOCK = threading.Lock()
_schema_ready = False


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None):
    url = normalize_database_url(url) if url else get_settings().database_url
    kwargs: dict = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif url.startswith("postgresql"):
        # Disable automatic prepared statements for PgBouncer transaction poolers (e.g. Supabase :6543).
        kwargs["pool_pre_ping"] = True
        kwargs["connect_args"] = {"prepare_threshold": None}
    return create_engine(url, **kwargs)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def ensure_schema() -> None:
    """On Vercel cold starts, run Alembic migrations once if tables do not exist yet."""
    global _schema_ready
    if _schema_ready or not os.environ.get("VERCEL"):
        return
    with _SCHEMA_LOCK:
        if _schema_ready:
            return
        if not inspect(engine).has_table("users"):
            from alembic import command
            from alembic.config import Config

            ini = Path(__file__).resolve().parents[1] / "alembic.ini"
            cfg = Config(str(ini))
            cfg.set_main_option("script_location", str(ini.parent / "migrations"))
            cfg.set_main_option("prepend_sys_path", str(ini.parent))
            if engine.dialect.name == "postgresql":
                with engine.connect() as conn:
                    conn.execute(text("SELECT pg_advisory_lock(8421903)"))
                    try:
                        if not inspect(conn).has_table("users"):
                            command.upgrade(cfg, "head")
                    finally:
                        conn.execute(text("SELECT pg_advisory_unlock(8421903)"))
                        conn.commit()
            else:
                command.upgrade(cfg, "head")
        _schema_ready = True


def get_db() -> Iterator[Session]:
    ensure_schema()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
