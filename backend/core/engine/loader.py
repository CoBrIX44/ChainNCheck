"""Load and validate rules/*.yaml."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import yaml

from core.engine.types import Rule

_DEFAULT = Path(__file__).resolve().parents[3] / "rules"
SEVERITIES = {"critical", "major", "minor", "info"}
REQUIRED = {"id", "title", "category", "severity", "check", "message", "comment"}


class RuleError(ValueError):
    pass


def rules_dir() -> Path:
    return Path(os.environ.get("RULES_DIR", _DEFAULT))


def load_rules(root: Path | None = None) -> list[Rule]:
    d = root or rules_dir()
    rules: list[Rule] = []
    seen: set[str] = set()
    for p in sorted(d.glob("*.yaml")):
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or []
        if not isinstance(data, list):
            raise RuleError(f"{p.name}: expected a list of rules")
        for raw in data:
            missing = REQUIRED - raw.keys()
            if missing:
                raise RuleError(f"{p.name}: rule {raw.get('id', '?')} missing {sorted(missing)}")
            if raw["severity"] not in SEVERITIES:
                raise RuleError(f"{p.name}: {raw['id']} has invalid severity {raw['severity']!r}")
            if raw["id"] in seen:
                raise RuleError(f"duplicate rule id {raw['id']}")
            seen.add(raw["id"])
            rules.append(Rule.from_dict(raw))
    return rules


def rules_hash(rules: list[Rule]) -> str:
    return hashlib.sha256("|".join(f"{r.id}:{r.version}" for r in rules).encode()).hexdigest()[:16]
