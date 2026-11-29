"""Ask-the-DPR: BM25 retrieval over page passages + matching extracted facts, with an optional
LLM answer whose citations must be verbatim on the cited page (otherwise the answer is dropped and the
retrieved passages are returned instead)."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from core.extract.facts import Fact
from core.llm import LLMClient, LLMUnavailable, load_prompt

_STOP = set(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "what's",
        "whats",
        "there",
        "their",
        "than",
        "then",
        "into",
        "per",
        "any",
        "all",
    ]
)
# light domain synonym expansion (query side)
_SYNONYMS = {
    "msa": ["design", "traffic", "standard", "axles"],
    "tpc": ["total", "project", "cost"],
    "cost": ["crore", "estimate", "tpc"],
    "length": ["km", "total"],
    "cbr": ["subgrade", "soaked"],
    "eirr": ["economic", "irr"],
    "bridges": ["bridge"],
    "culverts": ["culvert"],
    "speed": ["design"],
    "gradient": ["grade", "profile"],
    "radius": ["curve"],
    "lanes": ["lane", "carriageway"],
    "forest": ["clearance", "diversion"],
    "land": ["acquisition", "village"],
    "traffic": ["aadt", "pcu", "cvpd"],
}


def tokens(text: str) -> list[str]:
    toks = re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower())
    return [t for t in toks if t not in _STOP and (len(t) > 1 or t.isdigit())]


@dataclass
class Passage:
    doc: str
    page: int
    section: str | None
    text: str
    tf: Counter[str] = field(default_factory=Counter)
    length: int = 0


def passages_from_pages(pages: list[tuple[str, int, str | None, str]], lines_per: int = 6) -> list[Passage]:
    """Split pages into overlapping windows of lines so snippets stay short and specific."""
    out: list[Passage] = []
    for doc, page, section, text in pages:
        lines = [ln for ln in (text or "").splitlines() if ln.strip()]
        step = max(1, lines_per // 2)
        for i in range(0, max(1, len(lines)), step):
            chunk = " ".join(lines[i : i + lines_per])
            if not chunk:
                continue
            toks = tokens(chunk)
            out.append(Passage(doc, page, section, chunk, Counter(toks), len(toks)))
            if i + lines_per >= len(lines):
                break
    return out


def bm25(
    query: list[str], docs: list[Passage], k1: float = 1.4, b: float = 0.75
) -> list[tuple[float, Passage]]:
    if not docs or not query:
        return []
    n = len(docs)
    avg = sum(d.length for d in docs) / n or 1.0
    df = Counter(t for d in docs for t in set(d.tf))
    scored = []
    for d in docs:
        s = 0.0
        for t in query:
            f = d.tf.get(t, 0)
            if not f:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * d.length / avg))
        if s > 0:
            scored.append((s, d))
    return sorted(scored, key=lambda x: -x[0])


def expand(q: list[str]) -> list[str]:
    out = list(q)
    for t in q:
        out += _SYNONYMS.get(t, [])
    return out


# words that appear in most fact keys and so carry no signal for matching ("project.*", "...value")
_FACT_STOP = {"project", "value", "cr", "rs", "km", "pct", "design"}


def match_facts(question: list[str], facts: list[Fact], canonical: set[int], limit: int = 8) -> list[Fact]:
    qs = set(expand(question)) - _FACT_STOP
    scored = []
    for i, f in enumerate(facts):
        if i not in canonical or f.key.startswith("mention."):
            continue
        words = (
            set(
                tokens(
                    f.key.replace(".", " ").replace("_", " ") + " " + (f.label or "") + " " + (f.entity or "")
                )
            )
            - _FACT_STOP
        )
        overlap = len(qs & words)
        if overlap:
            scored.append((overlap + (0.5 if f.entity is None else 0), f))
    scored.sort(key=lambda x: -x[0])
    return [f for _, f in scored[:limit]]


_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "insufficient": {"type": "boolean"},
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
    "required": ["answer", "insufficient", "citations"],
}


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def ask(
    question: str,
    pages: list[tuple[str, int, str | None, str]],
    facts: list[Fact],
    canonical: set[int],
    llm: LLMClient | None = None,
    k: int = 6,
) -> dict[str, Any]:
    q = tokens(question)
    ps = passages_from_pages(pages)
    ranked = bm25(expand(q), ps)
    # one passage per page in the top-k (diversity), keep order
    top, seen = [], set()
    for score, p in ranked:
        if (p.doc, p.page) in seen:
            continue
        seen.add((p.doc, p.page))
        top.append((score, p))
        if len(top) == k:
            break
    result: dict[str, Any] = {
        "question": question,
        "mode": "extractive",
        "answer": None,
        "citations": [],
        "passages": [
            {
                "doc": p.doc,
                "page": p.page,
                "section": p.section,
                "snippet": p.text[:600],
                "score": round(s, 2),
            }
            for s, p in top
        ],
        "facts": match_facts(q, facts, canonical),
    }
    if llm is None or not top:
        return result
    system, version = load_prompt("dpr_qa")
    body = "".join(f"[{p.doc} | page {p.page}]\n{p.text}\n\n" for _, p in top)
    try:
        out = llm.structured(
            task="answer_question",
            schema=_SCHEMA,
            system=system,
            role="reason",
            prompt_version=version,
            user=f"Question: {question}\n\nPassages:\n{body}",
        )
    except LLMUnavailable:
        return result
    by_page = {(p.doc, p.page): p.text for _, p in top}
    cites = [
        c
        for c in out.get("citations", [])
        if _norm(str(c.get("quote", "")))
        and _norm(str(c.get("quote", ""))) in _norm(by_page.get((c.get("doc"), c.get("page")), ""))
    ]
    if out.get("insufficient"):
        result.update(mode="llm", answer=None, insufficient=True)
    elif out.get("answer") and cites:
        result.update(mode="llm", answer=str(out["answer"]).strip(), citations=cites)
    # an answer without a verifiable citation is discarded: the extractive result stands
    return result
