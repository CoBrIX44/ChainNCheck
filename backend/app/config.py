import os
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs use the psycopg3 driver and strip pooler-only query params."""
    url = url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgres://")
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("postgresql+psycopg://"):
        parsed = urlsplit(url)
        params = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k not in {"pgbouncer", "supa"}
        ]
        url = urlunsplit(parsed._replace(query=urlencode(params)))
    return url


def _default_database_url() -> str:
    for key in ("POSTGRES_URL", "POSTGRES_URL_NON_POOLING", "POSTGRES_PRISMA_URL", "DIRECT_URL"):
        if val := os.environ.get(key):
            return normalize_database_url(val)
    for key, val in sorted(os.environ.items()):
        if key.endswith("_POSTGRES_URL") and val:
            return normalize_database_url(val)
    return "sqlite:////tmp/chainncheck.db" if os.environ.get("VERCEL") else "sqlite:///./chainncheck.db"


def _default_storage_dir() -> str:
    return "/tmp/chainncheck/files" if os.environ.get("VERCEL") else "./data/files"


def _default_llm_cache_dir() -> str:
    return "/tmp/chainncheck/llm_cache" if os.environ.get("VERCEL") else "./data/llm_cache"


class Settings(BaseSettings):
    """Runtime configuration, read from environment / .env.

    Local dev without Docker defaults to SQLite; docker compose sets a Postgres URL.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(default_factory=_default_database_url)
    redis_url: str = "redis://localhost:6379/0"
    storage_dir: str = Field(default_factory=_default_storage_dir)
    jwt_secret: str = "dev-insecure-secret-change-me-before-any-deploy"
    jwt_ttl_minutes: int = 60 * 12
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]
    pipeline_mode: str = "inline"  # inline (FastAPI background thread) | celery
    max_upload_mb: int = 500
    llm_cache_dir: str = Field(default_factory=_default_llm_cache_dir)

    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    model_classify: str = "claude-haiku-5-5"
    model_extract: str = "claude-sonnet-5-5"
    model_reason: str = "claude-opus-5-5"
    embed_model: str = "BAAI/bge-m3"

    @field_validator("database_url", mode="before")
    @classmethod
    def _clean_database_url(cls, v: object) -> str:
        if isinstance(v, str) and v.strip():
            return normalize_database_url(v)
        return _default_database_url()


@lru_cache
def get_settings() -> Settings:
    return Settings()
