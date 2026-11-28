"""Tests for the evaluation harness (scorer + golden DPR generator)."""

import json

import openpyxl
import pymupdf
import pytest
from eval.golden.build import build_variant, load_defects
from eval.golden.truth import build_truth, design_msa
from eval.score import score

EXPECTED = [
    {
        "id": "D01",
        "expect": ["CONS-01"],
        "tolerated": [],
        "severity": "critical",
        "locations": [{"doc": "vol1.pdf", "page": 3, "cell": None}],
        "chainage_from": None,
        "chainage_to": None,
    },
    {
        "id": "D11",
        "expect": ["GEOM-02"],
        "tolerated": [],
        "severity": "critical",
        "locations": [{"doc": "vol1.pdf", "page": 9, "cell": None}],
        "chainage_from": 38.4,
        "chainage_to": 38.4,
    },
    {
        "id": "D18",
        "expect": ["COST-01"],
        "tolerated": ["COST-03"],
        "severity": "critical",
        "locations": [{"doc": "boq.xlsx", "page": None, "cell": "Bill 4!F5"}],
        "chainage_from": None,
        "chainage_to": None,
    },
]


def F(rule, sev="major", **kw):
    return {"rule_id": rule, "severity": sev, **kw}


def test_perfect_findings():
    s = score(
        [
            F("CONS-01", evidence=[{"doc": "vol1.pdf", "page": 3}]),
            F("GEOM-02", chainage_from=38.3),
            F("COST-01", evidence=[{"doc": "boq.xlsx", "cell": "Bill 4!F9"}]),
        ],
        EXPECTED,
    )
    assert s.recall == 1.0 and s.precision == 1.0


def test_wrong_location_is_false_positive():
    s = score([F("CONS-01", evidence=[{"doc": "vol1.pdf", "page": 12}])], EXPECTED)
    assert s.recall == 0 and len(s.fp) == 1 and s.precision == 0


def test_page_tolerance_and_chainage_tolerance():
    s = score(
        [
            F("CONS-01", evidence=[{"doc": "vol1.pdf", "page": 4}]),
            F("GEOM-02", chainage_from=38.85, chainage_to=39.0),
        ],
        EXPECTED,
    )
    assert set(s.detected) == {"D01", "D11"}


def test_tolerated_duplicate_and_noise_are_neutral():
    s = score(
        [
            F("COST-01", "critical", evidence=[{"doc": "boq.xlsx", "cell": "Bill 4!F5"}]),
            F("COST-01", "critical", evidence=[{"doc": "boq.xlsx", "cell": "Bill 4!F6"}]),
            F("COST-03", "major"),
            F("COMP-06", "minor"),
        ],
        EXPECTED,
    )
    assert len(s.tp) == 1 and len(s.duplicates) == 1 and len(s.tolerated) == 1 and len(s.noise) == 1
    assert s.fp == [] and s.precision == 1.0


def test_clean_variant_false_alarms():
    s = score([F("GEOM-04", "major"), F("COMP-08", "minor")], [])
    assert s.false_alarms == 1


def test_msa_formula():
    # IRC:37 worked check: 365 * ((1.05^20 - 1)/0.05) * 4200 * 0.75 * 3.5 / 1e6
    assert design_msa(4200, 0.05, 20, 0.75, 3.5) == pytest.approx(133.07, abs=0.01)


def test_truth_is_internally_consistent():
    t = build_truth()
    p = t["project"]
    segs = t["segments"]
    assert segs[0]["from_km"] == p["start_km"] and segs[-1]["to_km"] == p["end_km"]
    assert all(a["to_km"] == b["from_km"] for a, b in zip(segs, segs[1:], strict=False))
    assert t["grades"][-1]["to_km"] == p["end_km"]
    for c in t["curves"]:  # default-threshold compliance: R >= V^2 / (127 (e + f)), e=0.07, f=0.15
        assert c["radius_m"] >= c["design_speed"] ** 2 / (127 * 0.22)
    for g in t["grades"]:
        assert abs(g["gradient_pct"]) <= (2.5 if g["terrain"] == "plain" else 3.3)
    for b in t["boq"]:
        assert b["amount"] == pytest.approx(b["qty"] * b["rate"])
        assert abs(b["rate"] / t["sor"][b["item_no"]] - 1) <= 0.05
    assert sum(1 for s in t["structures"] if s["type"] == "minor_bridge") == 8
    assert sum(s["cbr"] for s in t["soil_samples"]) / len(t["soil_samples"]) == pytest.approx(8.0)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import eval.golden.build as b

    out = tmp_path_factory.mktemp("golden")
    orig = b.OUT
    b.OUT = out
    try:
        truth, defects = build_truth(), load_defects()
        build_variant("clean", truth, [])
        build_variant("defected", truth, defects)
    finally:
        b.OUT = orig
    return out


def test_every_defect_has_a_location(built):
    expected = json.loads((built / "defected" / "expected.json").read_text())
    assert len(expected) == 20
    for d in expected:
        assert d["locations"], d["id"]


def test_planted_values_present_only_in_defected(built):
    expected = {d["id"]: d for d in json.loads((built / "defected" / "expected.json").read_text())}
    probes = {"D01": "49.6", "D10": "NH-1187", "D16": "IRC:37-2012", "D20": "TBD", "D02": "48+900"}
    for did, needle in probes.items():
        loc = expected[did]["locations"][0]
        defected = pymupdf.open(built / "defected" / loc["doc"])[loc["page"] - 1].get_text()
        clean = pymupdf.open(built / "clean" / loc["doc"])[loc["page"] - 1].get_text()
        assert needle in defected and needle not in clean, did


def test_boq_amount_defect(built):
    ws = openpyxl.load_workbook(built / "defected" / "boq.xlsx")["Bill 4"]
    row = next(r for r in ws.iter_rows(values_only=True) if r[0] == "4.03")
    assert row[5] - row[3] * row[4] == pytest.approx(12_500_000)


def test_clean_variant_has_no_defects(built):
    assert json.loads((built / "clean" / "expected.json").read_text()) == []


def test_oracle_findings_score_perfectly(built):
    """Sanity check of the whole harness: findings derived from expected.json must score 100 %."""
    expected = json.loads((built / "defected" / "expected.json").read_text())
    oracle = [
        {
            "rule_id": d["expect"][0],
            "severity": d["severity"],
            "evidence": [{k: v for k, v in loc.items() if v is not None} for loc in d["locations"]],
            "chainage_from": d["chainage_from"],
            "chainage_to": d["chainage_to"],
        }
        for d in expected
    ]
    s = score(oracle, expected)
    assert s.recall == 1.0 and s.precision == 1.0
