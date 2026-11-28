"""Versioned prompt loader. Prompts live in <repo>/prompts/<name>.v<N>.md (highest N wins)."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

_DEFAULT_DIR = Path(__file__).resolve().parents[3] / "prompts"


def prompts_dir() -> Path:
    return Path(os.environ.get("PROMPTS_DIR", _DEFAULT_DIR))


@lru_cache
def load_prompt(name: str) -> tuple[str, str]:
    """Return (text, version) of the newest prompt version."""
    found = []
    for p in prompts_dir().glob(f"{name}.v*.md"):
        m = re.fullmatch(rf"{re.escape(name)}\.v(\d+)\.md", p.name)
        if m:
            found.append((int(m.group(1)), p))
    if not found:
        raise FileNotFoundError(f"no prompt named {name!r} in {prompts_dir()}")
    ver, path = max(found)
    return path.read_text(encoding="utf-8"), f"v{ver}"
