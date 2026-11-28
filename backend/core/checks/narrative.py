"""Narrative checks: superseded code citations (deterministic) and LLM-reviewed questions with
mandatory verbatim citations."""

from __future__ import annotations

from collections.abc import Iterator

from core.checks.pavement import parse_code, superseded
from core.checks.util import where
from core.engine.context import ReviewContext
from core.engine.registry import check
from core.engine.types import Evidence, Result, Rule, fail, unable
from core.extract.facts import Fact
from core.llm import LLMUnavailable, load_prompt


@check("superseded_codes")
def superseded_codes(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    found: dict[str, tuple[str, list[Fact]]] = {}
    for f in ctx.model.all("mention.code_ref"):
        p = parse_code(str(f.value))
        if p and (cur := superseded(ctx, *p)):
            found.setdefault(f"{p[0]}-{p[1]}", (f"{p[0]}-{cur}", []))[1].append(f)
    for cited, (current, facts) in found.items():
        yield fail(
            facts[:10],
            key=cited,
            cited=cited,
            current=current,
            where=", ".join(dict.fromkeys(where(f) for f in facts[:5])),
        )


_SCHEMA = {
    "type": "object",
    "properties": {
        "problems": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "explanation": {"type": "string"},
                    "citations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "doc": {"type": "string"},
                                "page": {"type": "integer"},
                                "quote": {"type": "string"},
                            },
                            "required": ["doc", "page", "quote"],
                        },
                    },
                },
                "required": ["explanation", "citations"],
            },
        }
    },
    "required": ["problems"],
}
MAX_CHARS = 24000


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def llm_review(ctx: ReviewContext, rule: Rule, question: str, sections: list[str]) -> Iterator[Result]:
    if ctx.llm is None or ctx.page_text is None:
        yield unable("needs an LLM provider (not configured)", key="llm")
        return
    refs = [p for s in sections for p in ctx.sections().get(s, [])]
    if not refs:
        yield unable(f"none of the sections {', '.join(sections)} were found", key="sections")
        return
    texts: dict[tuple[str, int], str] = {}
    body, size = [], 0
    for p in refs:
        t = ctx.page_text(p.doc, p.page)
        chunk = f"[{p.doc} | page {p.page}]\n{t}\n"
        if size + len(chunk) > MAX_CHARS:
            break
        texts[(p.doc, p.page)] = t
        body.append(chunk)
        size += len(chunk)
    system, version = load_prompt("narrative_check")
    try:
        out = ctx.llm.structured(
            task="review_narrative",
            schema=_SCHEMA,
            system=system,
            role="reason",
            prompt_version=version,
            user=f"Question: {question}\n\n" + "".join(body),
        )
    except LLMUnavailable:
        yield unable("LLM provider unavailable", key="llm")
        return
    for i, prob in enumerate(out.get("problems", [])):
        ev = []
        for c in prob.get("citations", []):
            page_text = texts.get((c.get("doc"), c.get("page")))
            quote = str(c.get("quote", ""))
            if page_text and quote and _norm(quote) in _norm(page_text):
                ev.append(Evidence(c["doc"], c["page"], quote=quote))
        if ev:  # hallucination guard: no verified citation, no finding
            yield fail(
                ev,
                key=f"{i}:{ev[0].loc()}:{_norm(prob['explanation'])[:60]}",
                origin="llm",
                confidence=0.6,
                explanation=str(prob["explanation"]).strip(),
            )


@check("llm_contradictions")
def llm_contradictions(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    yield from llm_review(
        ctx,
        rule,
        "Do any statements contradict each other (e.g. a bypass said not to be proposed "
        "while bypass chainages are given, or different lane configurations described)?",
        ["executive_summary", "introduction", "design_standards", "geometric_design", "conclusions"],
    )


@check("llm_unsupported_recommendations")
def llm_unsupported_recommendations(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    yield from llm_review(
        ctx,
        rule,
        "Are any recommendations (lane configuration, bypasses, structures, mode of "
        "implementation) not supported by the analysis presented?",
        ["executive_summary", "traffic", "economics", "conclusions"],
    )


@check("llm_foreign_project_text")
def llm_foreign_project_text(ctx: ReviewContext, rule: Rule) -> Iterator[Result]:
    yield from llm_review(
        ctx,
        rule,
        "Does any text appear to be copied from a different project (place names, "
        "highway numbers, lengths or features that do not belong to this project)?",
        ["executive_summary", "introduction", "conclusions", "environment"],
    )
