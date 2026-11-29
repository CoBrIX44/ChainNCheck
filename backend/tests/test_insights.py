"""Overview (strip / completeness / cost), Ask-the-DPR and rule overrides with dry run."""

import pytest

from core.extract.facts import Fact
from core.llm import FakeClient
from core.qa import ask, bm25, passages_from_pages, tokens
from tests.conftest import register
from tests.test_findings_api import boq, report_pdf


@pytest.fixture
def project(client, tmp_path, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path / "files"))
    register(client, "admin@x.in")  # first user -> admin
    pid = client.post("/projects", json={"name": "Tiny", "states": []}).json()["id"]
    client.post(
        f"/projects/{pid}/documents",
        files=[
            ("files", ("report.pdf", report_pdf("2.9"), "application/pdf")),
            ("files", ("boq.xlsx", boq(), "application/octet-stream")),
        ],
    )
    client.post(f"/projects/{pid}/process")
    return pid


# ---------------------------------------------------------------- overview
def test_overview_strip_pins_and_completeness(client, project):
    o = client.get(f"/projects/{project}/overview").json()
    s = o["strip"]
    assert s["start_km"] == 0.0 and s["end_km"] == 4.0  # from homogeneous sections
    assert [g["id"] for g in s["grades"]] == ["V-01", "V-02"] and s["grades"][0]["gradient_pct"] == 2.9
    pins = {p["rule_id"] for p in o["pins"]}
    assert "GEOM-04" in pins  # 2.9 % > 2.5 % plain ruling gradient, pinned at km 0-2
    c = o["completeness"]
    assert 0 < c["score"] < 1 and c["total"] == len(c["items"])
    assert any(i["key"] == "design_standards" and i["present"] for i in c["items"])
    assert any(i["key"] == "traffic" and not i["present"] for i in c["items"])
    assert o["review"]["readiness"] == "not_ready" and o["review"]["open_major"] >= 1


def test_rejected_findings_leave_the_strip(client, project):
    g = next(f for f in client.get(f"/projects/{project}/findings").json() if f["rule_id"] == "GEOM-04")
    client.patch(f"/findings/{g['id']}", json={"status": "rejected", "reason": "survey error"})
    assert "GEOM-04" not in {p["rule_id"] for p in client.get(f"/projects/{project}/overview").json()["pins"]}


# ---------------------------------------------------------------- ask
PAGES = [
    ("vol1.pdf", 3, "executive_summary", "Salient features\nTotal Project Cost (Rs crore) 943.35\nEIRR 17.8"),
    ("vol1.pdf", 11, "pavement", "Design inputs\nDesign traffic (msa) 98.0\nSubgrade CBR (%) 10.0"),
    ("vol1.pdf", 18, "cost_estimate", "Abstract\nTotal Project Cost (TPC) 905.95\nCivil cost per km 11.2"),
]


def test_retrieval_ranks_relevant_pages_and_expands_synonyms():
    ps = passages_from_pages(PAGES)
    top = bm25(tokens("design msa") + ["design", "traffic"], ps)
    assert top[0][1].page == 11
    res = ask("What is the TPC?", PAGES, [], set())
    assert {p["page"] for p in res["passages"][:2]} == {3, 18}  # both disagreeing values surface
    assert res["mode"] == "extractive" and res["answer"] is None


def test_answer_needs_verbatim_citation():
    good = FakeClient(
        lambda t, u: {
            "answer": "Design traffic is 98 msa.",
            "insufficient": False,
            "citations": [{"doc": "vol1.pdf", "page": 11, "quote": "Design traffic (msa) 98.0"}],
        }
    )
    res = ask("design msa?", PAGES, [], set(), good)
    assert (
        res["mode"] == "llm" and res["answer"] == "Design traffic is 98 msa." and len(res["citations"]) == 1
    )
    made_up = FakeClient(
        lambda t, u: {
            "answer": "It is 150 msa.",
            "insufficient": False,
            "citations": [{"doc": "vol1.pdf", "page": 11, "quote": "150 msa"}],
        }
    )
    res = ask("design msa?", PAGES, [], set(), made_up)
    assert res["answer"] is None and res["mode"] == "extractive"  # unverifiable -> discarded


def test_fact_matching_uses_keys_and_labels():
    facts = [
        Fact("pavement.design_msa", 98.0, "vol1.pdf", page=11, label="Design traffic (msa)"),
        Fact("project.eirr_pct", 17.8, "vol1.pdf", page=3),
    ]
    res = ask("what is the design traffic msa", PAGES, facts, {0, 1})
    assert res["facts"][0].key == "pavement.design_msa"


def test_ask_endpoint(client, project):
    r = client.post(
        f"/projects/{project}/ask", json={"question": "What is the gradient between km 0 and km 2?"}
    )
    body = r.json()
    assert r.status_code == 200 and body["llm"] is False and body["passages"]
    assert body["passages"][0]["document_id"] and body["passages"][0]["page"] == 1
    assert any(f["key"] == "grade.gradient_pct" for f in body["facts"])
    assert client.post(f"/projects/{project}/ask", json={"question": "x"}).status_code == 422


# ---------------------------------------------------------------- rule admin
def test_override_validation_dry_run_and_effect(client, project):
    rules = {r["id"]: r for r in client.get("/rules").json()}
    assert rules["CONS-01"]["default_params"] == {"tolerance_km": 0.05} and not rules["CONS-01"]["overridden"]

    bad = client.put("/rules/CONS-01/override", json={"params": {"nope": 1}})
    assert bad.status_code == 422 and "unknown parameter" in bad.json()["detail"]
    assert client.put("/rules/CONS-01/override", json={"params": {"tolerance_km": "big"}}).status_code == 422

    # dry run: disabling GEOM-04 would remove its finding on this project; nothing is saved
    d = client.post("/rules/GEOM-04/dry-run", json={"project_id": project, "enabled": False}).json()
    assert len(d["current"]) == 1 and d["proposed"] == [] and len(d["removed"]) == 1
    assert client.get("/rules").json() == list(rules.values())

    # severity override applies on the next check run, and reset restores the default
    r = client.put("/rules/GEOM-04/override", json={"severity": "critical"}).json()
    assert r["severity"] == "critical" and r["default_severity"] == "major" and r["overridden"]
    client.post(f"/projects/{project}/checks")
    g = next(f for f in client.get(f"/projects/{project}/findings").json() if f["rule_id"] == "GEOM-04")
    assert g["severity"] == "critical"
    assert client.delete("/rules/GEOM-04/override").json()["severity"] == "major"


def test_rule_admin_requires_admin(client, project):
    client.cookies.clear()
    register(client, "rev@x.in")
    assert client.put("/rules/GEOM-04/override", json={"enabled": False}).status_code == 403
    assert client.post("/rules/GEOM-04/dry-run", json={"project_id": project}).status_code == 403
    assert len(client.get("/rules").json()) >= 40  # catalogue is readable by everyone


def test_db_review_matches_in_memory_pipeline(client, golden, tmp_path, monkeypatch):
    """Facts reloaded from the DB must rebuild the same model (extraction order kept), so the API's
    findings equal the pure pipeline's on the defected golden DPR."""
    from app.config import get_settings
    from core.pipeline import review_package

    monkeypatch.setattr(get_settings(), "storage_dir", str(tmp_path / "files"))
    register(client, "det@x.in")
    pid = client.post("/projects", json={"name": "Determinism", "states": []}).json()["id"]
    files = [
        ("files", (p.name, p.read_bytes()))
        for p in sorted((golden / "defected").iterdir())
        if p.suffix in (".pdf", ".xlsx")
    ]
    client.post(f"/projects/{pid}/documents", files=files)
    client.post(f"/projects/{pid}/process")
    api = {
        (f["rule_id"], f["message"])
        for f in client.get(f"/projects/{pid}/findings", params={"include_info": True}).json()
    }
    core = {(f["rule_id"], f["message"]) for f in review_package(golden / "defected")}
    assert api == core


def test_boolean_facts_survive_the_database(client, project):
    """'False' must come back as False (a bypass flag read as the string 'False' would be truthy)."""
    bypass = client.get(f"/projects/{project}/facts", params={"key": "segment.bypass"}).json()
    assert [f["value"] for f in bypass] == [False]  # extracted from "Existing alignment", stored as text
    o = client.get(f"/projects/{project}/overview").json()
    assert o["strip"]["segments"] and all(s["bypass"] is False for s in o["strip"]["segments"])
    clearance_labels = {i["label"] for i in o["completeness"]["items"] if i["group"] == "Clearances"}
    assert "CRZ clearance status" in clearance_labels
