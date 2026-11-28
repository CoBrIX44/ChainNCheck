"""Rule engine + individual checks. Each check gets a fail case, a pass case and (where it can't
evaluate) a missing-input case, built from small hand-made fact sets."""

from pathlib import Path

import pytest

from core.checks.pavement import design_msa, parse_code
from core.checks.util import struct_type
from core.engine.context import PageRef, ReviewContext
from core.engine.loader import RuleError, load_rules
from core.engine.registry import load_all
from core.engine.runner import render, run_rules
from core.extract.facts import Fact
from core.kb import load_kb
from core.model.builder import build_model

RULES = {r.id: r for r in load_rules()}


def F(key, value, page=1, entity=None, doc="vol1.pdf", section=None, ch=None, cell=None, quote=None):
    return Fact(
        key,
        value,
        doc,
        page=page if cell is None else None,
        cell=cell,
        entity=entity,
        section=section,
        quote=quote if quote is not None else str(value),
        chainage_from=ch[0] if ch else None,
        chainage_to=ch[1] if ch else None,
    )


def run(rule_id, facts, sections=(), llm=None, page_text=None):
    pages = [PageRef("vol1.pdf", i + 1, s) for i, s in enumerate(sections)]
    ctx = ReviewContext(build_model(list(facts)), pages, load_kb(), llm, page_text)
    return run_rules(ctx, [RULES[rule_id]])


def blocking(findings):
    return [f for f in findings if f.severity != "info"]


# ---------------------------------------------------------------- engine
def test_every_rule_has_a_registered_check():
    checks = load_all()
    assert len(RULES) >= 40
    assert [r.id for r in RULES.values() if r.check not in checks] == []


def test_rule_loader_rejects_bad_definitions(tmp_path):
    (tmp_path / "x.yaml").write_text(
        "- {id: A, title: t, category: c, severity: fatal, check: x, message: m, comment: c}"
    )
    with pytest.raises(RuleError):
        load_rules(tmp_path)
    (tmp_path / "x.yaml").write_text("- {id: A, title: t}")
    with pytest.raises(RuleError):
        load_rules(tmp_path)


def test_render_is_safe_with_missing_vars_and_specs():
    assert render("{a} and {b}", {"a": 1}) == "1 and {b}"
    assert render("{d:+.0f}%", {"d": -21.4}) == "-21%"
    assert render("{d:+.0f}%", {"d": "x"}) == "x%"


def test_unable_to_evaluate_is_reported_not_silently_passed():
    out = run("GEOM-02", [])
    assert len(out) == 1 and out[0].severity == "info" and "Could not evaluate" in out[0].message


def test_findings_always_carry_evidence_and_stable_keys():
    facts = [
        F("project.length_km", 49.6, 3, section="executive_summary"),
        F("boq.project_length_km", 48.6, cell="Abstract!B2", doc="boq.xlsx"),
    ]
    a, b = run("CONS-01", facts), run("CONS-01", facts)
    assert len(a) == 1 and a[0].evidence and a[0].dedupe_key == b[0].dedupe_key


# ---------------------------------------------------------------- consistency
def test_cons01_length_disagreement_lists_all_sources():
    out = run(
        "CONS-01",
        [
            F("project.length_km", 49.6, 3),
            F("boq.project_length_km", 48.6, cell="Abstract!B2"),
            F("project.start_km", 0.0, 3),
            F("project.end_km", 48.6, 3),
        ],
    )
    assert len(out) == 1 and out[0].severity == "critical"
    assert "49.6 km" in out[0].message and "48.6 km" in out[0].message
    assert (
        run("CONS-01", [F("project.length_km", 48.6), F("boq.project_length_km", 48.62, cell="A!B2")]) == []
    )


def test_cons03_gap_and_overlap():
    facts = [
        F("segment.from_km", 0.0, entity="S1"),
        F("segment.to_km", 12.5, entity="S1"),
        F("segment.from_km", 12.8, entity="S2"),
        F("segment.to_km", 18.0, entity="S2"),
        F("segment.from_km", 17.5, entity="S3"),
        F("segment.to_km", 20.0, entity="S3"),
    ]
    kinds = sorted(f.message.split()[0] for f in run("CONS-03", facts))
    assert kinds == ["gap", "overlap"]


def test_cons04_counts_and_unreadable_gad_downgrade():
    facts = [
        F("structure.type", "Minor bridge", entity="MNB-1"),
        F("structure.chainage", 1.0, entity="MNB-1"),
        F("structure.type", "Minor bridge", entity="MNB-2"),
        F("structure.chainage", 2.0, entity="MNB-2"),
        F("structures.count.minor_bridge", 3, 3),
        F("gad.type", "minor bridge", entity="MNB-1", doc="v3.pdf"),
        F("gad.chainage", 2.0, entity="GAD-p9", doc="v3.pdf"),
    ]
    out = run("CONS-04", facts)
    assert len(out) == 1 and "3 (summary" in out[0].message
    ok = facts[:4] + [
        F("gad.type", "minor bridge", entity="MNB-1", doc="v3.pdf"),
        F("gad.chainage", 2.0, entity="GAD-p9", doc="v3.pdf"),
    ]
    assert [f.severity for f in run("CONS-04", ok)] == ["minor"]  # explained by an unreadable title block


def test_cons09_project_identity_uses_majority():
    facts = [F("mention.project_nh", "NH-1099", p, quote="A - B Section of NH-1099") for p in (1, 2, 3)]
    facts.append(F("mention.project_nh", "NH-1187", 20, quote="X - Y Section of NH-1187"))
    out = run("CONS-09", facts)
    assert len(out) == 1 and "NH-1187" in out[0].message and out[0].evidence[0].page == 20


# ---------------------------------------------------------------- geometry / pavement / cost
SEG = [
    F("segment.from_km", 30.0, entity="S5", ch=(30, 48.6)),
    F("segment.to_km", 48.6, entity="S5", ch=(30, 48.6)),
    F("segment.terrain", "rolling", entity="S5", ch=(30, 48.6)),
    F("segment.design_speed", 80, entity="S5", ch=(30, 48.6)),
]


@pytest.mark.parametrize("radius,fires", [(180, True), (230, False), (229.0, True)])
def test_geom02_radius_boundary(radius, fires):
    # R_min for 80 km/h, e=0.07, f=0.15 = 6400 / 27.94 = 229.06 m
    facts = SEG + [
        F("curve.chainage", 38.4, entity="C-09", ch=(38.4, 38.4)),
        F("curve.radius_m", radius, entity="C-09", ch=(38.4, 38.4)),
    ]
    assert bool(blocking(run("GEOM-02", facts))) is fires


def test_geom04_uses_terrain_of_segment():
    g = [
        F("grade.from_km", 40.0, entity="V-21", ch=(40, 42)),
        F("grade.to_km", 42.0, entity="V-21", ch=(40, 42)),
    ]
    assert blocking(run("GEOM-04", SEG + g + [F("grade.gradient_pct", 4.1, entity="V-21", ch=(40, 42))]))
    assert not blocking(run("GEOM-04", SEG + g + [F("grade.gradient_pct", -3.3, entity="V-21", ch=(40, 42))]))


def test_geom06_clearance_by_structure_type():
    vup = [
        F("structure.type", "vehicular underpass (vup)", entity="VUP-2"),
        F("structure.chainage", 37.4, entity="VUP-2"),
        F("structure.vertical_clearance_m", 5.0, entity="VUP-2"),
    ]
    assert [f.severity for f in run("GEOM-06", vup)] == ["critical"]
    assert run("GEOM-06", vup[:2] + [F("structure.vertical_clearance_m", 5.5, entity="VUP-2")]) == []


def test_pave01_recompute_matches_irc37_formula():
    assert design_msa(4200, 5, 20, 0.75, 3.5) == pytest.approx(133.07, abs=0.01)
    base = [
        F("pavement.cvpd", 4200),
        F("pavement.growth_rate_pct", 5.0),
        F("pavement.design_life_yr", 20),
        F("pavement.vdf", 3.5),
        F("pavement.ldf", 0.75),
    ]
    assert run("PAVE-01", base + [F("pavement.design_msa", 133.1)]) == []
    out = run("PAVE-01", base + [F("pavement.design_msa", 98)])
    assert out[0].severity == "critical" and "133.1 msa" in out[0].message
    assert run("PAVE-01", base[:2])[0].severity == "info"  # inputs missing -> not evaluated


def test_pave02_and_narr02_superseded_codes():
    assert parse_code("designed as per IRC : 37 - 2012") == ("IRC:37", 2012)
    assert blocking(run("PAVE-02", [F("pavement.code_ref", "IRC:37-2012")]))
    assert run("PAVE-02", [F("pavement.code_ref", "IRC:37-2018")]) == []
    assert blocking(run("NARR-02", [F("mention.code_ref", "IRC:SP:84-2014", 5)]))


def test_cost01_item_and_bill_totals():
    items = [
        F("boq_item.qty", 100, entity="4.03", cell="Bill 4!D5"),
        F("boq_item.rate_rs", 9800, entity="4.03", cell="Bill 4!E5"),
        F("boq_item.amount_rs", 990000, entity="4.03", cell="Bill 4!F5"),
        F("boq_item.bill", "4", entity="4.03", cell="Bill 4!A5"),
        F("boq.bill_total_rs", 990000, entity="4", cell="Bill 4!F9"),
    ]
    out = run("COST-01", items)
    assert len(out) == 1 and "item 4.03" in out[0].message and "980,000.00" in out[0].message


def test_cost02_rate_vs_sor():
    assert blocking(run("COST-02", [F("boq_item.rate_rs", 3290, entity="3.02", cell="B!E4")]))
    assert run("COST-02", [F("boq_item.rate_rs", 2400, entity="3.02", cell="B!E4")]) == []


# ---------------------------------------------------------------- completeness / environment
def test_comp01_missing_chapters_and_comp08_placeholders():
    out = run("COMP-01", [], sections=["executive_summary", "traffic"])
    assert len(out) >= 10 and all(f.severity == "major" for f in out)
    assert (
        len(run("COMP-08", [F("mention.placeholder", "TBD", 16), F("mention.placeholder", "TBD", 16)])) == 1
    )


def test_env01_unconfirmed_forest_clearance():
    c = [
        F("clearance.type", "Forest diversion (FC Act)", entity="1"),
        F("clearance.status", "Stage-I approval: TBD", entity="1"),
    ]
    assert blocking(run("ENV-01", c))
    ok = [c[0], F("clearance.status", "Stage-I approval obtained", entity="1")]
    assert run("ENV-01", ok) == []


def test_llm_narrative_checks_require_verified_citations():
    from core.llm import FakeClient

    text = "No bypass is proposed. The bypass from km 18+000 to km 24+000 is recommended."
    llm = FakeClient(
        lambda task, user: {
            "problems": [
                {
                    "explanation": "Bypass both denied and proposed.",
                    "citations": [{"doc": "vol1.pdf", "page": 1, "quote": "No bypass is proposed."}],
                },
                {
                    "explanation": "Invented.",
                    "citations": [{"doc": "vol1.pdf", "page": 1, "quote": "not on the page"}],
                },
            ]
        }
    )
    out = run("NARR-01", [], sections=["executive_summary"], llm=llm, page_text=lambda d, p: text)
    assert [f.message for f in out] == ["Bypass both denied and proposed."] and out[0].origin == "llm"
    assert run("NARR-01", [], sections=["executive_summary"])[0].severity == "info"  # no LLM configured


def test_struct_type_normalisation():
    assert struct_type("Vehicular underpass (VUP)") == "vup"
    assert struct_type("RCC Box Culvert") == "box_culvert"
    assert struct_type("Road over bridge (ROB)") == "rob"
    assert struct_type("retaining wall") is None


# ---------------------------------------------------------------- golden gate (M2)
def test_golden_defects_detected_and_clean_is_quiet(golden):
    import json

    from eval.score import score

    from core.pipeline import review_package

    expected = json.loads((golden / "defected" / "expected.json").read_text())
    s = score(review_package(golden / "defected"), expected)
    assert s.recall >= 0.95, sorted(d["id"] for d in expected if d["id"] not in s.detected)
    assert s.precision >= 0.9, [(f["rule_id"], f["message"]) for f in s.fp]
    clean = score(review_package(golden / "clean"), [])
    assert clean.false_alarms == 0, [(f["rule_id"], f["message"]) for f in clean.fp]
    _ = Path
