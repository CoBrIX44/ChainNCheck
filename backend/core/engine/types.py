"""Engine data types: rules, check results, evidence, findings."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from core.extract.facts import Fact
from core.ingest.types import BBox

if TYPE_CHECKING:
    from core.engine.context import ReviewContext

Severity = Literal["critical", "major", "minor", "info"]


@dataclass
class Rule:
    id: str
    title: str
    category: str
    severity: Severity
    check: str
    message: str
    comment: str
    reference: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    verify: bool = True
    enabled: bool = True
    version: str = ""  # content hash of the YAML definition

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Rule:
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d and k != "version"}
        digest = hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]
        return cls(**known, version=digest)


@dataclass
class Evidence:
    doc: str | None
    page: int | None = None
    cell: str | None = None
    bbox: BBox | None = None
    quote: str = ""
    role: str = "reported"  # reported | conflicting | reference | context
    fact: Fact | None = None

    @classmethod
    def of(cls, f: Fact, role: str = "reported") -> Evidence:
        return cls(f.doc, f.page, f.cell, f.bbox, f.quote, role, f)

    def loc(self) -> str:
        return f"{self.doc}|{self.page}|{self.cell}"


@dataclass
class Result:
    kind: Literal["fail", "unable"]
    vars: dict[str, Any] = field(default_factory=dict)
    evidence: list[Evidence] = field(default_factory=list)
    chainage: tuple[float | None, float | None] = (None, None)
    computed: dict[str, Any] = field(default_factory=dict)
    key: str | None = None  # stable identity for dedupe (defaults to evidence locations)
    severity: Severity | None = None  # override rule default
    confidence: float | None = None
    origin: str = "auto"


def fail(
    evidence: Iterable[Evidence | Fact | None] = (),
    key: str | None = None,
    chainage: tuple[float | None, float | None] = (None, None),
    computed: dict[str, Any] | None = None,
    severity: Severity | None = None,
    origin: str = "auto",
    confidence: float | None = None,
    **vars: Any,
) -> Result:
    ev = [e if isinstance(e, Evidence) else Evidence.of(e) for e in evidence if e is not None]
    return Result("fail", vars, ev, chainage, computed or {}, key, severity, confidence, origin)


def unable(missing: str, key: str | None = None) -> Result:
    return Result("unable", {"missing": missing}, key=key or missing)


CheckFn = Callable[["ReviewContext", Rule], Iterable[Result]]


@dataclass
class Finding:
    rule_id: str
    rule_version: str
    category: str
    severity: Severity
    title: str
    message: str
    suggested_comment: str
    evidence: list[Evidence]
    dedupe_key: str
    chainage_from: float | None = None
    chainage_to: float | None = None
    computed: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.9
    origin: str = "auto"
    reference: str = ""
    verify: bool = False

    def to_eval(self) -> dict[str, Any]:
        """Shape consumed by eval/score.py."""
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "evidence": [{"doc": e.doc, "page": e.page, "cell": e.cell} for e in self.evidence],
            "chainage_from": self.chainage_from,
            "chainage_to": self.chainage_to,
            "message": self.message,
        }
