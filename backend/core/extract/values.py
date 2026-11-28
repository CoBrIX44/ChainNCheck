"""Value parsers. Each returns the parsed value or raises ValueError."""

from __future__ import annotations

import re
from collections.abc import Callable

from core.chainage import parse_chainage

_NUM = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?|[-+]?\.\d+")


def num(text: str) -> float:
    """First number in text; Indian digit grouping (1,23,45,678) and stray spaces tolerated."""
    t = text.replace("−", "-").strip()
    m = _NUM.search(t)
    if not m:
        raise ValueError(f"no number in {text!r}")
    return float(m.group(0).replace(",", ""))


def integer(text: str) -> int:
    v = num(text)
    if v != int(v):
        raise ValueError(f"not an integer: {text!r}")
    return int(v)


def km(text: str) -> float:
    m = re.search(r"(?:km\.?\s*)?\d{1,4}\s*\+\s*\d{1,3}|(?:km\.?\s*)\d{1,4}(?:\.\d+)?", text, re.I)
    if not m:
        raise ValueError(f"no chainage in {text!r}")
    return parse_chainage(m.group(0))


def km_range(text: str) -> tuple[float, float]:
    found = re.findall(r"(?:km\.?\s*)?\d{1,4}\s*\+\s*\d{1,3}", text, re.I)
    if len(found) < 2:
        raise ValueError(f"no chainage range in {text!r}")
    return parse_chainage(found[0]), parse_chainage(found[1])


def text(t: str) -> str:
    s = " ".join(t.split())
    if not s or s in {"-", "--", "—"}:
        raise ValueError("empty")
    return s


def optional_num(t: str) -> float:
    """Like num, but '-' / 'NA' / blank mean 'not applicable' → ValueError (no fact emitted)."""
    s = t.strip()
    if s in {"", "-", "--", "NA", "N/A", "Nil", "nil"}:
        raise ValueError("not applicable")
    return num(s)


def span(t: str) -> str:
    """Span arrangement, spacing normalised: '2 x15.0 m' / '2x 15.0m' -> '2 x 15.0 m'."""
    s = text(t)
    s = re.sub(r"\s*[xX]\s*(?=\d)", " x ", s)
    s = re.sub(r"(\d)\s*m\b", r"\1 m", s)
    return s


def lower(t: str) -> str:
    return text(t).lower()


def yes_no_bypass(t: str) -> bool:
    return "bypass" in t.lower() or "realign" in t.lower()


PARSERS: dict[str, Callable[[str], object]] = {
    "num": num,
    "int": integer,
    "km": km,
    "text": text,
    "optnum": optional_num,
    "lower": lower,
    "span": span,
    "bypass": yes_no_bypass,
}
