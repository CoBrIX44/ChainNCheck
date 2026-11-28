"""Title-block / annotation extraction from drawing sheets (plan & profile, TCS, GAD)."""

from __future__ import annotations

import re

from core.extract.facts import Fact
from core.extract.values import km, num, span
from core.ingest.types import DocumentData, PageData

_CH = r"(km\.?\s*\d{1,4}\s*\+\s*\d{1,3})"
_ID = r"([A-Z]{2,5}[- ]?\d{1,3}[A-Z]?)"
_DWG_NO = re.compile(r"drawing\s*no\.?\s*:?\s*([A-Z]{1,5}[-/ ]?\d{1,4}[A-Z]?)", re.I)


def _fact(
    page: PageData,
    doc: str,
    key: str,
    value: float | str,
    quote: str,
    entity: str,
    ch: tuple[float | None, float | None] = (None, None),
    unit: str | None = None,
) -> Fact:
    return Fact(
        key=key,
        value=value,
        doc=doc,
        page=page.page_no,
        bbox=page.find_bbox(quote.split(":")[-1].strip()[:20]) or page.find_bbox(quote[:20]),
        quote=quote,
        unit=unit,
        entity=entity,
        section=page.section,
        chainage_from=ch[0],
        chainage_to=ch[1],
        extractor="drawing_title_block",
        confidence=0.85 if not page.is_ocr else 0.75 * (page.ocr_conf or 1.0),
    )


def _dwg_id(page: PageData, prefix: str) -> str:
    m = _DWG_NO.search(page.text)
    return m.group(1).replace(" ", "") if m else f"{prefix}-p{page.page_no}"


def plan_profile(page: PageData, doc: str) -> list[Fact]:
    out: list[Fact] = []
    sheet = _dwg_id(page, "PP")
    m = re.search(rf"from\s*{_CH}\s*to\s*{_CH}", page.text, re.I)
    if m:
        a, b = km(m.group(1)), km(m.group(2))
        out.append(_fact(page, doc, "pp_sheet.from_km", a, " ".join(m.group(0).split()), sheet, (a, b), "km"))
        out.append(_fact(page, doc, "pp_sheet.to_km", b, " ".join(m.group(0).split()), sheet, (a, b), "km"))
    for m in re.finditer(rf"{_ID}\s*@\s*{_CH}", page.text):
        c = km(m.group(2))
        out.append(
            _fact(
                page,
                doc,
                "pp_mark.chainage",
                c,
                " ".join(m.group(0).split()),
                m.group(1).replace(" ", ""),
                (c, c),
                "km",
            )
        )
    return out


def typical_cross_section(page: PageData, doc: str) -> list[Fact]:
    out: list[Fact] = []
    tcs = _dwg_id(page, "TCS")
    rng = re.search(rf"applicable\s*:?\s*{_CH}\s*to\s*{_CH}", page.text, re.I)
    ch = (km(rng.group(1)), km(rng.group(2))) if rng else (None, None)
    if rng:
        q = " ".join(rng.group(0).split())
        out.append(_fact(page, doc, "tcs.from_km", ch[0], q, tcs, ch, "km"))  # type: ignore[arg-type]
        out.append(_fact(page, doc, "tcs.to_km", ch[1], q, tcs, ch, "km"))  # type: ignore[arg-type]
    cw = re.search(r"carriageway\s*(?:(\d)\s*x\s*)?(\d+(?:\.\d+)?)\s*m", page.text, re.I)
    if cw:
        q = " ".join(cw.group(0).split())
        out.append(_fact(page, doc, "tcs.carriageway_w", float(cw.group(2)), q, tcs, ch, "m"))
        if cw.group(1):
            out.append(_fact(page, doc, "tcs.carriageways", float(cw.group(1)), q, tcs, ch))
    for key, rx in (
        ("paved_shoulder_w", r"paved shoulder"),
        ("earthen_shoulder_w", r"earthen shoulder"),
        ("median_w", r"median"),
        ("row_w", r"\bROW\b|right of way"),
    ):
        m = re.search(rf"(?:{rx})\s*:?\s*(\d+(?:\.\d+)?)\s*m\b", page.text, re.I)
        if m:
            out.append(
                _fact(page, doc, f"tcs.{key}", float(m.group(1)), " ".join(m.group(0).split()), tcs, ch, "m")
            )
    return out


def gad(page: PageData, doc: str) -> list[Fact]:
    out: list[Fact] = []
    m = re.search(rf"structure\s*:?\s*{_ID}(?:\s*\(([^)]+)\))?", page.text, re.I)
    if m:
        sid = m.group(1).replace(" ", "")
    elif re.search(rf"chainage\s*:?\s*{_CH}", page.text, re.I):
        sid = f"GAD-p{page.page_no}"  # unreadable title line: keep the drawing, never guess its structure
    else:
        return out
    if m and m.group(2):
        out.append(
            _fact(page, doc, "gad.type", m.group(2).strip().lower(), " ".join(m.group(0).split()), sid)
        )
    c = re.search(rf"chainage\s*:?\s*{_CH}", page.text, re.I)
    ch: tuple[float | None, float | None] = (None, None)
    if c:
        v = km(c.group(1))
        ch = (v, v)
        out.append(_fact(page, doc, "gad.chainage", v, " ".join(c.group(0).split()), sid, ch, "km"))
    s = re.search(r"span arrangement\s*:?\s*([^\n]+)", page.text, re.I)
    if s:
        out.append(_fact(page, doc, "gad.span", span(s.group(1)), " ".join(s.group(0).split()), sid, ch))
    vc = re.search(r"vertical clearance\s*:?\s*(\d+(?:\.\d+)?)\s*m", page.text, re.I)
    if vc:
        out.append(
            _fact(
                page,
                doc,
                "gad.vertical_clearance_m",
                num(vc.group(1)),
                " ".join(vc.group(0).split()),
                sid,
                ch,
                "m",
            )
        )
    if not m:
        for f in out:
            f.flags.append("structure_id_unreadable")
    return out


def extract_drawings(doc: DocumentData) -> list[Fact]:
    facts: list[Fact] = []
    for page in doc.pages:
        if page.section == "drawing_plan_profile":
            facts += plan_profile(page, doc.filename)
        elif page.section == "drawing_tcs":
            facts += typical_cross_section(page, doc.filename)
        elif page.section == "drawing_gad":
            facts += gad(page, doc.filename)
    return facts
