"""Findings API: produced after processing, reviewer decisions, fact edits re-run checks, stale handling."""

import io

import openpyxl
import pymupdf
import pytest

from tests.conftest import register


def report_pdf(gradient: str) -> bytes:
    """Tiny report with a design-standards table and a vertical profile table."""
    doc = pymupdf.open()
    p = doc.new_page()
    y = 60

    def line(t, size=10):
        nonlocal y
        p.insert_text((50, y), t, fontsize=size)
        y += 18

    def table(rows, widths):
        nonlocal y
        for r in rows:
            x = 50
            for cell, w in zip(r, widths, strict=True):
                p.draw_rect(pymupdf.Rect(x, y - 12, x + w, y + 4), color=(0, 0, 0), width=0.5)
                p.insert_text((x + 3, y), cell, fontsize=9)
                x += w
            y += 16
        y += 12

    line("5 Design Standards", 14)
    table(
        [
            ["Section", "From", "To", "Terrain", "Design speed", "Remarks"],
            ["S1", "km 0+000", "km 4+000", "Plain", "100", "Existing alignment"],
        ],
        [50, 70, 70, 60, 70, 110],
    )
    line("6 Alignment and Geometric Design", 14)
    table(
        [
            ["Grade", "From", "To", "Gradient (%)", "Terrain"],
            ["V-01", "km 0+000", "km 2+000", gradient, "Plain"],
            ["V-02", "km 2+000", "km 4+000", "1.0", "Plain"],
        ],
        [60, 80, 80, 80, 80],
    )
    out = doc.tobytes()
    doc.close()
    return out


def boq() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bill 1"
    ws.append(["Item No.", "Description", "Unit", "Quantity", "Rate (Rs)", "Amount (Rs)"])
    ws.append(["2.01", "Construction of embankment", "cum", 1000, 285, 300000])  # 285000 expected
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def project(client, tmp_path, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path / "files"))
    register(client, "rev@x.in")
    pid = client.post("/projects", json={"name": "Tiny"}).json()["id"]
    client.post(
        f"/projects/{pid}/documents",
        files=[
            ("files", ("report.pdf", report_pdf("2.9"), "application/pdf")),
            ("files", ("boq.xlsx", boq(), "application/octet-stream")),
        ],
    )
    assert client.post(f"/projects/{pid}/process").status_code == 202
    assert client.get(f"/projects/{pid}/status").json()["status"] == "reviewed"
    return pid


def by_rule(client, pid, **params):
    out = {}
    for f in client.get(f"/projects/{pid}/findings", params=params).json():
        out.setdefault(f["rule_id"], []).append(f)
    return out


def test_findings_after_processing_with_evidence(client, project):
    fs = by_rule(client, project)
    g = fs["GEOM-04"][0]
    assert g["severity"] == "major" and "2.9%" in g["message"] and g["chainage_from"] == 0.0
    ev = g["evidence"][0]
    assert ev["filename"] == "report.pdf" and ev["page_no"] == 1 and ev["bbox"] and ev["fact_id"]
    c = fs["COST-01"][0]
    assert c["evidence"][0]["sheet"] == "Bill 1" and c["evidence"][0]["cell"] == "F2"
    assert all(f["evidence"] for fl in fs.values() for f in fl)
    info = by_rule(client, project, include_info=True)
    assert "GEOM-02" in info and info["GEOM-02"][0]["severity"] == "info"  # no curves -> not evaluated
    summary = client.get(f"/projects/{project}/findings/summary").json()
    assert summary["open_blocking"] == summary["by_severity"].get("critical", 0) + summary["by_severity"].get(
        "major", 0
    )


def test_decisions_survive_reruns_and_fact_edits_resolve_findings(client, project):
    g = by_rule(client, project)["GEOM-04"][0]
    assert client.patch(f"/findings/{g['id']}", json={"status": "rejected"}).status_code == 422
    r = client.patch(f"/findings/{g['id']}", json={"status": "accepted", "final_comment": "Revise profile."})
    assert r.json()["status"] == "accepted" and r.json()["final_comment"] == "Revise profile."

    client.post(f"/projects/{project}/checks")
    assert by_rule(client, project)["GEOM-04"][0]["status"] == "accepted"

    # reviewer corrects the gradient (OCR/typo) -> the accepted finding no longer fires -> stale, kept
    fact = next(
        f
        for f in client.get(f"/projects/{project}/facts", params={"key": "grade.gradient_pct"}).json()
        if f["entity"] == "V-01"
    )
    client.patch(f"/facts/{fact['id']}", json={"value": 1.9, "reason": "checked profile drawing"})
    stale = by_rule(client, project)["GEOM-04"][0]
    assert stale["id"] == g["id"] and stale["status"] == "stale"
    for _ in range(2):  # stale findings and their history survive further runs
        client.post(f"/projects/{project}/checks")
        assert by_rule(client, project)["GEOM-04"][0]["status"] == "stale"


def test_open_findings_that_stop_firing_are_removed(client, project):
    fact = next(
        f
        for f in client.get(f"/projects/{project}/facts", params={"key": "grade.gradient_pct"}).json()
        if f["entity"] == "V-01"
    )
    client.patch(f"/facts/{fact['id']}", json={"value": 1.9})
    assert "GEOM-04" not in by_rule(client, project)


def test_manual_finding_and_permissions(client, project):
    docs = {d["filename"]: d for d in client.get(f"/projects/{project}/documents").json()}
    m = client.post(
        f"/projects/{project}/findings",
        json={
            "title": "Drain missing",
            "message": "Side drain missing at km 1+200",
            "severity": "minor",
            "document_id": docs["report.pdf"]["id"],
            "page_no": 1,
            "bbox": [50, 60, 200, 80],
        },
    )
    assert m.status_code == 201 and m.json()["origin"] == "manual" and m.json()["evidence"][0]["page_no"] == 1
    client.post(f"/projects/{project}/checks")
    assert "Drain missing" in [f["title"] for f in client.get(f"/projects/{project}/findings").json()]

    client.cookies.clear()
    register(client, "consultant@x.in", role="consultant")
    any_id = m.json()["id"]
    assert client.patch(f"/findings/{any_id}", json={"status": "accepted"}).status_code in (403, 404)
    assert client.get(f"/projects/{project}/findings").status_code == 404
    assert len(client.get("/rules").json()) >= 40


def test_comment_matrix_export_xlsx_and_pdf(client, project):
    g = by_rule(client, project)["GEOM-04"][0]
    client.patch(
        f"/findings/{g['id']}", json={"status": "accepted", "final_comment": "Revise the profile at V-01."}
    )
    r = client.get(f"/projects/{project}/export", params={"fmt": "xlsx"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=4)]
    assert rows[0][:5] == ["Sl. No.", "Volume", "Page / Cell", "Chainage", "Observation"]
    assert rows[1][1] == "report.pdf" and rows[1][3] == "km 0+000 to km 2+000"
    assert rows[1][4] == "Revise the profile at V-01." and "[GEOM-04]" in rows[1][5]
    assert len(rows) == 2  # open findings excluded by default
    assert (
        len(
            list(
                openpyxl.load_workbook(
                    io.BytesIO(
                        client.get(
                            f"/projects/{project}/export", params={"fmt": "xlsx", "include_open": True}
                        ).content
                    )
                ).active.iter_rows()
            )
        )
        > 6
    )
    pdf = client.get(f"/projects/{project}/export", params={"fmt": "pdf"})
    assert pdf.headers["content-type"] == "application/pdf"
    text = pymupdf.open(stream=pdf.content, filetype="pdf")[0].get_text(
        flags=pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
    )
    assert "Comment matrix" in text and "Revise the profile at V-01." in text
    assert client.get(f"/projects/{project}/export", params={"fmt": "docx"}).status_code == 422


def test_sheet_window_around_cell(client, project):
    docs = {d["filename"]: d for d in client.get(f"/projects/{project}/documents").json()}
    w = client.get(f"/documents/{docs['boq.xlsx']['id']}/sheets/Bill 1", params={"cell": "F2"}).json()
    assert w["sheet"] == "Bill 1" and w["header"][0] == "Item No."
    assert any(c["ref"] == "F2" and c["value"] == 300000 for r in w["rows"] for c in r["cells"])
    assert client.get(f"/documents/{docs['boq.xlsx']['id']}/sheets/Nope").status_code == 404
    assert client.get(f"/documents/{docs['report.pdf']['id']}/sheets/Bill 1").status_code == 404
