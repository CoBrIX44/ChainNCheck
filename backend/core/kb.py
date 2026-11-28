"""Knowledge base loader (code editions, design parameters, checklists, cost benchmarks, SOR)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_DEFAULT = Path(__file__).resolve().parents[2] / "kb"


def kb_dir() -> Path:
    return Path(os.environ.get("KB_DIR", _DEFAULT))


@lru_cache
def load_kb(root: str | None = None) -> dict[str, Any]:
    d = Path(root) if root else kb_dir()

    def y(name: str) -> dict[str, Any]:
        p = d / name
        return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}

    sor: dict[str, dict[str, Any]] = {}
    for p in sorted(d.glob("sor_*.yaml")):
        sor.update((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("items", {}))
    return {
        "codes": y("codes.yaml").get("codes", {}),
        "design": y("design_params.yaml"),
        "checklist": y("checklist.yaml"),
        "cost": y("cost_benchmarks.yaml"),
        "sor": sor,
    }
