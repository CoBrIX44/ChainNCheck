from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment / .env.

    Local dev without Docker defaults to SQLite; docker compose sets a Postgres URL.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./chainncheck.db"
    redis_url: str = "redis://localhost:6379/0"
    storage_dir: str = "./data/files"
    jwt_secret: str = "dev-insecure-secret-change-me-before-any-deploy"
    jwt_ttl_minutes: int = 60 * 12
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]
    pipeline_mode: str = "inline"  # inline (FastAPI background thread) | celery
    max_upload_mb: int = 500
    llm_cache_dir: str = "./data/llm_cache"

    llm_provider: str = "anthropic"
    anthropic_api_key: str = ""
    model_classify: str = "claude-haiku-5-5"
    model_extract: str = "claude-sonnet-5-5"
    model_reason: str = "claude-opus-5-5"
    embed_model: str = "BAAI/bge-m3"


@lru_cache
def get_settings() -> Settings:
    return Settings()
