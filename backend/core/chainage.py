"""Chainage parsing/formatting. Internally chainage is float km (123.45 == km 123+450)."""

import re

_PLUS = re.compile(r"(?i)^\s*(?:km\.?\s*)?(\d{1,4})\s*\+\s*(\d{1,3})\s*$")
_DEC = re.compile(r"(?i)^\s*(?:km\.?\s*)?(\d{1,4}(?:\.\d+)?)\s*(?:km)?\s*$")


def parse_chainage(text: str) -> float:
    """Parse 'km 123+450', '123+450', 'Km 123.450', '123.45' → 123.45 (km).

    In the '+' form the part after '+' is metres (zero-padded or not: '12+5' = 12.005 km).
    """
    m = _PLUS.match(text)
    if m:
        metres = int(m.group(2))
        if metres >= 1000:
            raise ValueError(f"metres part must be < 1000: {text!r}")
        return int(m.group(1)) + metres / 1000
    m = _DEC.match(text)
    if m:
        return float(m.group(1))
    raise ValueError(f"not a chainage: {text!r}")


def format_chainage(km: float, prefix: bool = True) -> str:
    """123.45 → 'km 123+450'."""
    if km < 0:
        raise ValueError("chainage cannot be negative")
    metres_total = round(km * 1000)
    whole, metres = divmod(metres_total, 1000)
    s = f"{whole}+{metres:03d}"
    return f"km {s}" if prefix else s
