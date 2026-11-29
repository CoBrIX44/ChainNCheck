"""Unit tests for ingestion: OCR table reconstruction, phrase boxes, classification, value parsers."""

import pytest

from core.extract.values import integer, km, km_range, num, optional_num, span
from core.ingest.classify import classify_document, heading_section
from core.ingest.ocr import VRule, column_bounds, fix_ocr_text, split_at, tables_from_spans
from core.ingest.types import DocumentData, PageData, Span


def S(text, x0, y0, x1=None, h=10.0):
    return Span(text, (x0, y0, x1 if x1 is not None else x0 + 6 * len(text), y0 + h))


# ---------------------------------------------------------------- OCR tables
def test_tables_from_spans_rebuilds_columns_and_splits_merged_cells():
    # header: OCR merged "Clearance" and "Proposal" into one line spanning two columns
    spans = [S("ID", 50, 100), S("Type", 100, 100), S("Clearance Proposal", 200, 100, 330)]
    rows = [
        ("VUP-1", "Underpass", "5.5", "new"),
        ("CUL-01", "Culvert", "-", "reconstruct"),
        ("MNB-2", "Bridge", "-", "new"),
    ]
    for k, (a, b, c, d) in enumerate(rows):
        y = 120 + 20 * k
        spans += [S(a, 50, y), S(b, 100, y), S(c, 200, y), S(d, 280, y)]
    tables = tables_from_spans(spans, 1, 600)
    assert len(tables) == 1
    t = tables[0]
    assert t.header == ["ID", "Type", "Clearance", "Proposal"]
    assert t.rows[0] == ["VUP-1", "Underpass", "5.5", "new"]
    assert t.rows[1][3] == "reconstruct"
    assert len(t.cell_bboxes) == 3 and len(t.cell_bboxes[0]) == 4


def test_column_bounds_prefers_whitespace_rivers_over_noisy_rules():
    block = [[S("a", 10, 0), S("b", 100, 0)], [S("c", 10, 20), S("d", 100, 20)]]
    rule_inside_gap = [55.0]  # in the gap -> must not add an empty column
    assert len(column_bounds(block, rule_inside_gap)) == 3


def test_split_at_cuts_on_nearest_space():
    parts = split_at(Span("Vert. clearance Proposal", (0, 0, 240, 10)), [160])
    assert [p.text for p in parts] == ["Vert. clearance", "Proposal"]


def test_rules_only_tables_need_three_rows():
    spans = [S("Heading", 50, 100), S("just text", 50, 120)]
    assert tables_from_spans(spans, 1, 600, [VRule(40, 0, 900)]) == []


def test_fix_ocr_text():
    assert fix_ocr_text("The ElRR works out to 2 × 15.0 m") == "The EIRR works out to 2 x 15.0 m"
    assert fix_ocr_text("Total land") == "Total land"


# ---------------------------------------------------------------- phrase boxes
def test_find_bbox_over_word_spans_and_ocr_lines():
    words = PageData(
        1,
        600,
        800,
        "From km 0+000 to km 1+000",
        [
            S("From", 10, 10),
            S("km", 50, 10),
            S("0+000", 70, 10),
            S("to", 110, 10),
            S("km", 130, 10),
            S("1+000", 150, 10),
        ],
    )
    box = words.find_bbox("From km 0+000 to km 1+000")
    assert box is not None and box[0] == 10 and box[2] == pytest.approx(150 + 30)
    lines = PageData(1, 600, 800, "x", [S("Chainage: km 22+173", 10, 10)])
    assert lines.find_bbox("km 22+173") == lines.spans[0].bbox
    assert lines.find_bbox("not there") is None


# ---------------------------------------------------------------- classification
@pytest.mark.parametrize(
    "line,section",
    [
        ("7 Pavement Design", "pavement"),
        ("Executive Summary", "executive_summary"),
        ("Annexure 1 - Classified Traffic Volume Count Sheets", "annex_traffic_counts"),
        ("Chapter 4: Traffic Surveys and Analysis", "traffic"),
        ("7.3 Recommended pavement composition", None),
    ],
)
def test_heading_section(line, section):
    assert heading_section(line) == section


def _doc(pages):
    return DocumentData("v.pdf", "pdf", [PageData(i + 1, 600, 800, t, []) for i, t in enumerate(pages)])


def test_classify_inherits_and_ignores_running_headers_and_prose_mentions():
    header = "PROJECT X | Volume I"
    doc = _doc(
        [
            f"{header}\n8 Structures\nGeneral arrangement drawings are in Volume III.",
            f"{header}\nID Type Chainage\nMNB-1 Minor bridge km 1+000",
            f"{header}\n9 Junctions\ntext",
            f"{header}\nGENERAL ARRANGEMENT DRAWING\nStructure: MNB-1",
        ]
    )
    classify_document(doc)
    assert [p.section for p in doc.pages] == ["structures", "structures", "junctions", "drawing_gad"]
    assert doc.pages[1].section_conf < doc.pages[0].section_conf


# ---------------------------------------------------------------- value parsers
def test_value_parsers():
    assert num("Rs 1,23,45,678.50") == 12345678.5
    assert num("−1.08") == -1.08
    assert integer("24") == 24
    assert km("km 12+500") == 12.5 and km("Km. 0+005") == 0.005
    assert km_range("km 36+200 - km 37+000") == (36.2, 37.0)
    assert span("2 x15.0 m") == "2 x 15.0 m" and span("1x 20.0m") == "1 x 20.0 m"
    with pytest.raises(ValueError):
        optional_num("-")
    with pytest.raises(ValueError):
        integer("2.5")


def test_pdf_ligatures_are_expanded(tmp_path):
    import pymupdf

    from core.ingest.pdf import parse_pdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_htmlbox(
        pymupdf.Rect(50, 50, 400, 120), "<p style='font-family: serif'>The profile of the first office</p>"
    )
    doc.save(tmp_path / "lig.pdf")
    text = parse_pdf(tmp_path / "lig.pdf").pages[0].text
    assert "profile" in text and "first" in text and "ﬁ" not in text


def test_parallel_ocr_matches_sequential(golden, tmp_path):
    """Page-range parallel OCR must give exactly the pages, text and tables of a sequential parse."""
    import pymupdf
    from eval.golden.render import rasterize

    from core.ingest.pdf import MIN_PARALLEL_OCR, parse_pdf

    src = tmp_path / "part.pdf"
    with pymupdf.open(golden / "clean" / "vol1_main_report.pdf") as d:
        d.select(list(range(MIN_PARALLEL_OCR)))
        d.save(src)
    scanned = tmp_path / "scanned.pdf"
    rasterize(src, scanned)
    seq = parse_pdf(scanned, workers=1)
    par = parse_pdf(scanned, workers=2)
    assert [p.page_no for p in par.pages] == list(range(1, MIN_PARALLEL_OCR + 1))
    assert all(p.is_ocr for p in par.pages)
    assert [p.text for p in par.pages] == [p.text for p in seq.pages]
    assert [[t.rows for t in p.tables] for p in par.pages] == [[t.rows for t in p.tables] for p in seq.pages]
