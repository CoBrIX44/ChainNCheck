"""Comment matrix export (XLSX / PDF) in the reviewer-to-consultant format:
Sl. No · Volume · Page / Cell · Chainage · Observation · Reference · Severity · Consultant's reply."""

from __future__ import annotations

import io
import uuid
from datetime import date
from html import escape
from typing import Any

import openpyxl
import pymupdf
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as M

SEV_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}
HEADERS = [
    "Sl. No.",
    "Volume",
    "Page / Cell",
    "Chainage",
    "Observation",
    "Reference",
    "Severity",
    "Consultant's reply",
]


def _km(x: Any) -> str:
    if x is None:
        return ""
    m = round(float(x) * 1000)
    return f"km {m // 1000}+{m % 1000:03d}"


def _loc(filename: str, page: int | None, sheet: str | None, cell: str | None) -> str:
    if page:
        return f"{filename}: p.{page}"
    if sheet:
        return f"{filename}: {sheet}!{cell or ''}"
    return filename


def matrix_rows(db: Session, project_id: uuid.UUID, statuses: tuple[str, ...]) -> list[dict[str, str]]:
    findings = list(
        db.scalars(
            select(M.Finding).where(M.Finding.project_id == project_id, M.Finding.status.in_(statuses))
        )
    )
    findings.sort(key=lambda f: (SEV_ORDER.get(f.severity, 9), float(f.chainage_from or 0), f.rule_id or ""))
    rows = []
    for i, f in enumerate(findings, 1):
        ev = db.execute(
            select(M.FindingEvidence, M.Page.page_no, M.Sheet.name, M.Document.filename)
            .outerjoin(M.Page, M.FindingEvidence.page_id == M.Page.id)
            .outerjoin(M.Sheet, M.FindingEvidence.sheet_id == M.Sheet.id)
            .outerjoin(
                M.Document, (M.Document.id == M.Page.document_id) | (M.Document.id == M.Sheet.document_id)
            )
            .where(M.FindingEvidence.finding_id == f.id)
        ).all()
        vols = list(dict.fromkeys(fn for _, _, _, fn in ev if fn))
        locs = list(dict.fromkeys(_loc(fn, p, s, e.cell) for e, p, s, fn in ev if fn))
        ch = _km(f.chainage_from)
        if f.chainage_to is not None and f.chainage_from is not None and f.chainage_to != f.chainage_from:
            ch = f"{ch} to {_km(f.chainage_to)}"
        rows.append(
            {
                "Sl. No.": str(i),
                "Volume": ", ".join(vols),
                "Page / Cell": "; ".join(locs),
                "Chainage": ch,
                "Observation": f.final_comment or f.suggested_comment or f.message,
                "Reference": (f.reference or "") + (f" [{f.rule_id}]" if f.rule_id else " [manual]"),
                "Severity": f.severity.title(),
                "Consultant's reply": "",
            }
        )
    return rows


def to_xlsx(project: M.Project, rows: list[dict[str, str]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Comment matrix"
    ws.append([f"Comment matrix - {project.name}"])
    ws.append([f"NH: {project.nh_number or '-'}    Stage: {project.stage}    Date: {date.today():%d-%m-%Y}"])
    ws.append([])
    ws.append(HEADERS)
    bold, thin = Font(bold=True), Side(style="thin", color="999999")
    ws["A1"].font = Font(bold=True, size=13)
    for c in ws[4]:
        c.font = bold
        c.fill = PatternFill("solid", fgColor="E8EEF6")
    for r in rows:
        ws.append([r[h] for h in HEADERS])
    widths = [7, 22, 26, 22, 70, 34, 10, 40]
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    for row in ws.iter_rows(min_row=4, max_row=ws.max_row):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
    ws.freeze_panes = "A5"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(project: M.Project, rows: list[dict[str, str]]) -> bytes:
    cols = [
        "Sl. No.",
        "Volume",
        "Page / Cell",
        "Chainage",
        "Observation",
        "Reference",
        "Severity",
        "Consultant's reply",
    ]
    head = "".join(f"<th>{escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{escape(r[c])}</td>" for c in cols) + "</tr>" for r in rows) or (
        f"<tr><td colspan='{len(cols)}'>No findings in the selected status.</td></tr>"
    )
    html = f"""
    <h1>Comment matrix</h1>
    <p><b>{escape(project.name)}</b><br/>NH: {escape(project.nh_number or "-")}
    &nbsp; Stage: {escape(project.stage)} &nbsp; Date: {date.today():%d-%m-%Y}
    &nbsp; Observations: {len(rows)}</p>
    <table><tr>{head}</tr>{body}</table>"""
    css = """
    * { font-family: sans-serif; font-size: 7.5pt; }
    h1 { font-size: 13pt; margin: 0 0 4pt 0; }
    table { border-collapse: collapse; width: 100%; }
    th { background-color: #e8eef6; text-align: left; }
    th, td { border: 0.5pt solid #999; padding: 2pt; vertical-align: top; }
    """
    story = pymupdf.Story(html=html, user_css=css)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    rect = pymupdf.paper_rect("a4-l")
    where = rect + (28, 28, -28, -28)
    more = True
    while more:
        dev = writer.begin_page(rect)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()
