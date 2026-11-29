"""Effective rules = YAML definitions + admin overrides from the database."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as M
from core.engine.loader import load_rules
from core.engine.types import Rule, apply_override


def overrides(db: Session) -> dict[str, M.RuleOverride]:
    return {o.rule_id: o for o in db.scalars(select(M.RuleOverride))}


def override_dict(o: M.RuleOverride | None) -> dict[str, Any]:
    if o is None:
        return {}
    return {
        k: v
        for k, v in (("enabled", o.enabled), ("severity", o.severity), ("params", o.params))
        if v is not None
    }


def effective_rules(db: Session) -> list[Rule]:
    ovs = overrides(db)
    return [apply_override(r, override_dict(ovs.get(r.id))) for r in load_rules()]
