from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from core.llm import LLMClient, make_client


@lru_cache
def get_llm() -> LLMClient:
    s = get_settings()
    return make_client(
        s.llm_provider,
        s.anthropic_api_key,
        {"classify": s.model_classify, "extract": s.model_extract, "reason": s.model_reason},
        Path(s.llm_cache_dir),
    )
