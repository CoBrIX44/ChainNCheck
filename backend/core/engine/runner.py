"""Run rules over a ReviewContext and compose findings."""

from __future__ import annotations

import hashlib
import logging
import re
import string
from typing import Any

from core.engine.context import ReviewContext
from core.engine.registry import load_all
from core.engine.types import Evidence, Finding, Result, Rule

log = logging.getLogger(__name__)


class _Safe(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render(template: str, vars: dict[str, Any]) -> str:
    try:
        return string.Formatter().vformat(template, (), _Safe(vars))
    except (ValueError, TypeError, KeyError):
        # a format spec on a missing/odd value: drop the specs and substitute plain strings
        plain = re.sub(r"\{(\w+):[^{}]*\}", r"{\1}", template)
        return plain.format_map(_Safe({k: str(v) for k, v in vars.items()}))


def _dedupe_key(rule: Rule, res: Result) -> str:
    ident = res.key or "|".join(sorted({e.loc() for e in res.evidence}))
    return f"{rule.id}:{hashlib.sha1(ident.encode()).hexdigest()[:16]}"


def _compose(rule: Rule, res: Result) -> Finding:
    vars = {"ref": rule.reference, **res.vars}
    if res.kind == "unable":
        msg = f"Could not evaluate: {res.vars.get('missing', 'required data not found')}."
        return Finding(
            rule.id,
            rule.version,
            rule.category,
            "info",
            f"{rule.title} - not evaluated",
            msg,
            "",
            [],
            f"{rule.id}:unable:{res.key}",
            reference=rule.reference,
            verify=rule.verify,
            confidence=1.0,
        )
    ev = res.evidence
    ch0, ch1 = res.chainage
    confidences = [e.fact.confidence for e in ev if e.fact is not None]
    conf = res.confidence if res.confidence is not None else (min(confidences) if confidences else 0.8)
    return Finding(
        rule_id=rule.id,
        rule_version=rule.version,
        category=rule.category,
        severity=res.severity or rule.severity,
        title=rule.title,
        message=render(rule.message, vars),
        suggested_comment=render(rule.comment, vars),
        evidence=ev,
        dedupe_key=_dedupe_key(rule, res),
        chainage_from=ch0,
        chainage_to=ch1,
        computed=res.computed,
        confidence=round(conf, 3),
        origin=res.origin,
        reference=rule.reference,
        verify=rule.verify,
    )


def run_rules(ctx: ReviewContext, rules: list[Rule], only: set[str] | None = None) -> list[Finding]:
    checks = load_all()
    findings: dict[str, Finding] = {}
    for rule in rules:
        if not rule.enabled or (only and rule.id not in only):
            continue
        fn = checks.get(rule.check)
        if fn is None:
            log.error("rule %s references unknown check %s", rule.id, rule.check)
            continue
        try:
            results = list(fn(ctx, rule))
        except Exception as exc:  # noqa: BLE001 - one broken check must not stop the review
            log.exception("check %s failed", rule.id)
            results = [
                Result("unable", {"missing": f"check error ({type(exc).__name__}: {exc})"}, key="error")
            ]
        for res in results:
            f = _compose(rule, res)
            findings.setdefault(f.dedupe_key, f)
    return sorted(
        findings.values(),
        key=lambda f: (
            ["critical", "major", "minor", "info"].index(f.severity),
            f.rule_id,
            f.chainage_from or 0.0,
        ),
    )


def evidence_of(*facts: Any) -> list[Evidence]:
    return [Evidence.of(f) for f in facts if f is not None]
