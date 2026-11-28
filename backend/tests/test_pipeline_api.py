"""API flow: upload -> process (inline background task) -> status/facts/pages, plus failure isolation."""

import io

import openpyxl
import pymupdf
import pytest

from tests.conftest import register


def tiny_pdf() -> bytes:
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((50, 80), "Executive Summary", fontsize=15)
    p.insert_text((50, 120), "The project road has a total length of 12.4 km.", fontsize=10)
    out = doc.tobytes()
    doc.close()
    return out


def tiny_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    wb.active.append(["Project length (km)", 12.4])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def project(client, tmp_path, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path / "files"))
    register(client, "rev@x.in")
    return client.post("/projects", json={"name": "Tiny"}).json()["id"]


def test_upload_process_and_read_facts(client, project):
    pdf = tiny_pdf()
    files = [
        ("files", ("report.pdf", pdf, "application/pdf")),
        ("files", ("boq.xlsx", tiny_xlsx(), "application/octet-stream")),
    ]
    r = client.post(f"/projects/{project}/documents", files=files)
    assert r.status_code == 201 and {d["kind"] for d in r.json()} == {"pdf", "xlsx"}
    # same bytes again -> deduplicated, not a new document
    again = client.post(
        f"/projects/{project}/documents", files=[("files", ("copy.pdf", pdf, "application/pdf"))]
    )
    assert again.json()[0]["filename"] == "report.pdf"

    assert client.post(f"/projects/{project}/process").status_code == 202  # TestClient runs the task
    st = client.get(f"/projects/{project}/status").json()
    assert st["status"] == "extracted" and st["progress"]["stage"] == "done"

    facts = client.get(f"/projects/{project}/facts", params={"key": "project.length_km"}).json()
    assert [(f["value"], f["filename"], f["page_no"]) for f in facts] == [(12.4, "report.pdf", 1)]
    boq = client.get(f"/projects/{project}/facts", params={"key": "boq.project_length_km"}).json()
    assert boq[0]["sheet"] == "Sheet" and boq[0]["cell"] == "B1"

    docs = {d["filename"]: d for d in client.get(f"/projects/{project}/documents").json()}
    pdf_id = docs["report.pdf"]["id"]
    pg = client.get(f"/documents/{pdf_id}/pages/1").json()
    assert pg["section"] == "executive_summary" and pg["words"]
    img = client.get(f"/documents/{pdf_id}/pages/1/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert client.get(f"/documents/{pdf_id}/pages/9/image").status_code == 404

    edit = client.patch(f"/facts/{facts[0]['id']}", json={"value": 12.5, "reason": "survey"})
    assert edit.json()["edited_value"] == 12.5 and edit.json()["value"] == 12.4
    # reprocessing keeps the reviewer's correction
    client.post(f"/projects/{project}/process")
    again = client.get(f"/projects/{project}/facts", params={"key": "project.length_km"}).json()
    assert again[0]["edited_value"] == 12.5


def test_rejects_unsupported_and_isolates_bad_files(client, project):
    assert (
        client.post(
            f"/projects/{project}/documents",
            files=[("files", ("x.docx", b"hello", "application/octet-stream"))],
        ).status_code
        == 415
    )
    files = [
        ("files", ("broken.pdf", b"%PDF-1.4 not really", "application/pdf")),
        ("files", ("good.pdf", tiny_pdf(), "application/pdf")),
    ]
    client.post(f"/projects/{project}/documents", files=files)
    client.post(f"/projects/{project}/process")
    docs = {d["filename"]: d for d in client.get(f"/projects/{project}/documents").json()}
    assert docs["broken.pdf"]["status"] == "failed" and docs["broken.pdf"]["error"]
    assert docs["good.pdf"]["status"] == "processed"
    assert client.get(f"/projects/{project}/status").json()["status"] == "extracted"


def test_process_requires_documents_and_membership(client, project):
    assert client.post(f"/projects/{project}/process").status_code == 400
    client.cookies.clear()
    register(client, "other@x.in")
    assert client.post(f"/projects/{project}/process").status_code == 404
    assert client.get(f"/projects/{project}/facts").status_code == 404
