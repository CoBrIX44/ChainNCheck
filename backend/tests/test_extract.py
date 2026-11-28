"""Unit tests for extraction, verification, LLM fallbacks and the project model."""

import openpyxl
import pytest

from core.extract.boq import extract_boq
from core.extract.facts import Fact
from core.extract.llm_extract import fill_missing
from core.extract.specs import KV_SPECS, TABLE_SPECS
from core.extract.tables import Col, TableSpec, extract_tables, repair_ids
from core.extract.verify import verify
from core.ingest.types import DocumentData, PageData, Table
from core.ingest.xlsx import parse_xlsx
from core.llm import FakeClient, NullClient
from core.model.builder import build_model


def page(n, section, tables=(), text=""):
    return PageData(n, 600, 800, text, [], list(tables), section=section)


def T(n, header, rows, source="pdf"):
    return Table(
        n,
        (0, 0, 500, 100),
        header,
        rows,
        [(0, 20 * i, 500, 20 * i + 18) for i in range(len(rows))],
        source=source,
    )


def doc(*pages):
    return DocumentData("vol1.pdf", "pdf", list(pages))


def test_best_fit_spec_wins_grade_over_segment():
    t = T(
        1,
        ["Grade", "From", "To", "Gradient (%)", "Terrain"],
        [["V-01", "km 0+000", "km 2+000", "0.48", "Plain"]],
    )
    facts = extract_tables(doc(page(1, "geometric_design", [t])), TABLE_SPECS, KV_SPECS)
    assert {f.key for f in facts} == {"grade.from_km", "grade.to_km", "grade.gradient_pct", "grade.terrain"}
    assert all(f.entity == "V-01" for f in facts)
    g = next(f for f in facts if f.key == "grade.gradient_pct")
    assert g.value == 0.48 and g.chainage_from == 0.0 and g.chainage_to == 2.0 and g.bbox is not None


def test_headerless_continuation_on_next_page():
    hdr = ["ID", "Type", "Chainage", "Span arrangement", "Vert. clearance (m)", "Proposal"]
    p1 = page(1, "structures", [T(1, hdr, [["MNB-1", "Minor bridge", "km 1+000", "1 x 15.0 m", "-", "new"]])])
    p2 = page(
        2,
        "structures",
        [
            T(
                2,
                ["VUP-1", "Vehicular underpass", "km 2+000", "1 x 20.0 m", "5.5", "new"],
                [["CUL-01", "Box culvert", "km 3+000", "1 x 2.0 x 2.0 m", "-", "new"]],
            )
        ],
    )
    facts = extract_tables(doc(p1, p2), TABLE_SPECS, KV_SPECS)
    ids = {f.entity for f in facts if f.key == "structure.chainage"}
    assert ids == {"MNB-1", "VUP-1", "CUL-01"}
    vc = [f for f in facts if f.key == "structure.vertical_clearance_m"]
    assert [(f.entity, f.value) for f in vc] == [("VUP-1", 5.5)]  # '-' means not applicable


def test_kv_table_keys_depend_on_section():
    t = T(
        1,
        ["Design input", "Value"],
        [["Commercial vehicles per day", "3900"], ["Design traffic (msa)", "98"]],
    )
    pav = extract_tables(doc(page(1, "pavement", [t])), TABLE_SPECS, KV_SPECS)
    assert {(f.key, f.value) for f in pav} == {("pavement.cvpd", 3900.0), ("pavement.design_msa", 98.0)}
    assert extract_tables(doc(page(1, "road_safety", [t])), TABLE_SPECS, KV_SPECS) == []


def test_repair_ids_maps_ocr_lookalikes_only_with_dominant_prefix():
    rows = [{"id": "S1"}, {"id": "S2"}, {"id": "54"}, {"id": "S5"}]
    repair_ids(rows, "id")
    assert rows[2]["id"] == "S4" and rows[2]["_id_repaired"] == "54"
    mixed = [{"id": "12"}, {"id": "54"}]
    repair_ids(mixed, "id")
    assert mixed[1]["id"] == "54"


def test_llm_table_interpreter_maps_unknown_headers():
    spec = TableSpec(
        "curve",
        {"chainage": Col(["chainage"], "km", True), "radius_m": Col(["radius"], "num", True)},
        sections={"geometric_design"},
    )
    t = T(1, ["Pt", "Loc.", "R"], [["1", "km 3+200", "960"]])
    llm = FakeClient(lambda task, user: {"columns": {"chainage": 1, "radius_m": 2}})
    facts = extract_tables(doc(page(1, "geometric_design", [t])), [spec], [], llm)
    assert {(f.key, f.value) for f in facts} == {("curve.chainage", 3.2), ("curve.radius_m", 960.0)}
    assert facts[0].extractor == "table_llm_mapped" and llm.calls[0][0] == "map_columns"
    # a mapping that reuses a column is rejected
    bad = FakeClient(lambda task, user: {"columns": {"chainage": 1, "radius_m": 1}})
    assert extract_tables(doc(page(1, "geometric_design", [t])), [spec], [], bad) == []


def test_llm_fact_fallback_rejects_quotes_not_on_page():
    p = page(3, "pavement", text="The pavement is designed for 133 msa using IRC:37-2018.")
    d = doc(p)
    llm = FakeClient(
        lambda task, user: {
            "facts": [
                {"key": "pavement.design_msa", "value": 133, "page": 3, "quote": "designed for 133 msa"},
                {"key": "pavement.cbr", "value": 10, "page": 3, "quote": "CBR of 10%"},  # hallucinated
            ]
        }
    )
    facts = fill_missing(d, [], llm)
    assert [(f.key, f.value) for f in facts] == [("pavement.design_msa", 133.0)]
    assert fill_missing(d, [], None) == []
    assert fill_missing(d, [], NullClient()) == []  # unavailable provider degrades to nothing


def test_verify_flags():
    d = doc(page(1, "x", text="Length 48.6 km"))
    ok = Fact("project.length_km", 48.6, "vol1.pdf", page=1, quote="48.6 km")
    wrong_quote = Fact("project.length_km", 48.6, "vol1.pdf", page=1, quote="49.6 km")
    wrong_value = Fact("project.length_km", 50.0, "vol1.pdf", page=1, quote="48.6 km")
    nowhere = Fact("project.length_km", 48.6, "vol1.pdf")
    verify([ok, wrong_quote, wrong_value, nowhere], {"vol1.pdf": d})
    assert ok.flags == []
    assert "quote_not_on_page" in wrong_quote.flags and wrong_quote.confidence < ok.confidence
    assert "value_not_in_quote" in wrong_value.flags
    assert "no_provenance" in nowhere.flags


def test_boq_extraction(tmp_path):
    wb = openpyxl.Workbook()
    ab = wb.active
    ab.title = "Abstract"
    ab.append(["Project length (km)", 48.6])
    ws = wb.create_sheet("Bill 4")
    ws.append(["Bill No. 4 - Bituminous Courses"])
    ws.append(["Item No.", "Description", "Unit", "Quantity", "Rate (Rs)", "Amount (Rs)"])
    ws.append(["4.03", "DBM", "cum", 100, 9800, 990000])
    ws.append(["", "Total of Bill No. 4", "", "", "", 990000])
    wb.save(tmp_path / "boq.xlsx")
    facts = {(f.key, f.entity): f for f in extract_boq(parse_xlsx(tmp_path / "boq.xlsx"))}
    assert facts[("boq.project_length_km", None)].value == 48.6
    amt = facts[("boq_item.amount_rs", "4.03")]
    assert amt.value == 990000 and amt.cell == "Bill 4!F3"
    assert facts[("boq_item.bill", "4.03")].value == "4"
    assert facts[("boq.bill_total_rs", "4")].value == 990000


def test_model_canonical_and_chainage_index():
    exec_sum = Fact("project.length_km", 49.6, "v", page=3, section="executive_summary", confidence=0.8)
    intro = Fact("project.length_km", 48.6, "v", page=5, section="introduction", confidence=0.95)
    flagged = Fact(
        "project.length_km", 47.0, "v", page=6, section="executive_summary", flags=["quote_not_on_page"]
    )
    s1 = Fact("structure.chainage", 9.35, "v", page=12, entity="MJB-1", chainage_from=9.35, chainage_to=9.35)
    s2 = Fact("segment.from_km", 0.0, "v", page=8, entity="S1", chainage_from=0.0, chainage_to=12.5)
    m = build_model([exec_sum, intro, flagged, s1, s2])
    assert m.canonical("project.length_km") is exec_sum  # section authority beats confidence; flags lose
    assert len(m.all("project.length_km")) == 3  # disagreements are kept
    assert {it.entity for it in m.at(9.35)} == {"MJB-1", "S1"}
    assert [it.entity for it in m.overlapping(13, 20)] == []
    assert m.canonical_indices() == {0, 3, 4}


@pytest.mark.parametrize("variant", ["clean"])
def test_golden_extraction_accuracy(golden, variant):
    """M1 gate on the digital golden DPR: every expected value extracted correctly with provenance."""
    import json

    from eval.extract_eval import expectations, matches

    from core.pipeline import extract_package

    truth = json.loads((golden / variant / "truth.json").read_text())
    res = extract_package(golden / variant)
    exps = expectations(truth)
    wrong = [
        (e.key, e.entity, e.value, getattr(res.model.canonical(e.key, e.entity), "value", None))
        for e in exps
        if not ((f := res.model.canonical(e.key, e.entity)) and matches(e, f.value))
    ]
    assert len(exps) > 600
    assert wrong == []
