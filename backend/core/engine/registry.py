from __future__ import annotations

from collections.abc import Callable

from core.engine.types import CheckFn

CHECKS: dict[str, CheckFn] = {}


def check(name: str) -> Callable[[CheckFn], CheckFn]:
    def deco(fn: CheckFn) -> CheckFn:
        if name in CHECKS:
            raise ValueError(f"duplicate check {name}")
        CHECKS[name] = fn
        return fn

    return deco


def load_all() -> dict[str, CheckFn]:
    """Import every check module so their @check decorators register."""
    from core.checks import (  # noqa: F401
        completeness,
        consistency,
        cost,
        economics,
        environment,
        geometric,
        narrative,
        pavement,
    )

    return CHECKS
