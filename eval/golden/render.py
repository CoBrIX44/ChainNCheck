"""Render the golden DPR (PDF volumes + BOQ workbook) from a truth model + defect overrides.

Every value that a defect may alter is written through a *slot*. The renderer records where each
slot lands (document, page / sheet cell, chainage) so planted defects get exact expected locations.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
import pymupdf
from openpyxl.styles import Font

from eval.golden.truth import SEED, km

A4 = (595, 842)
A3L = (1191, 842)
MARGIN = 50
BANNER = "SYNTHETIC TEST DPR - NOT A REAL PROJECT"


# ---------------------------------------------------------------- slot context
@dataclass
class Ctx:
    overrides: dict[str, Any]
    locations: dict[str, list[dict]] = field(default_factory=dict)

    def value(self, slot: str, default: Any, loc: dict) -> Any:
        self.locations.setdefault(slot, []).append(loc)
        if slot not in self.overrides:
            return default
        op = self.overrides[slot]
        if "set" in op:
            return op["set"]
        if "add" in op:
            return round(default + op["add"], 6)
        if "mul" in op:
            return round(default * op["mul"], 6)
        raise ValueError(f"override for {slot} needs set/add/mul: {op}")

    def unused_overrides(self) -> list[str]:
        return [s for s in self.overrides if s not in self.locations]


@dataclass
class S:
    """Lazy table cell bound to a slot; resolved when the row is placed on a page."""

    slot: str
    default: Any
    fmt: Callable[[Any], str] = str
    chainage: tuple[float, float] | None = None


# ---------------------------------------------------------------- PDF writer
class PdfDoc:
    def __init__(self, filename: str, title: str, ctx: Ctx, header: str, size=A4):
        self.filename, self.title, self.ctx, self.header = filename, title, ctx, header
        self.w, self.h = size
        self.doc = pymupdf.open()
        self.page: pymupdf.Page | None = None
        self.y = 0.0

    # -- slots
    def v(self, slot: str, default: Any, chainage: tuple[float, float] | None = None) -> Any:
        loc = {"doc": self.filename, "page": self.page_no}
        if chainage:
            loc["chainage_from"], loc["chainage_to"] = chainage
        return self.ctx.value(slot, default, loc)

    @property
    def page_no(self) -> int:
        return len(self.doc)

    # -- layout primitives
    def new_page(self) -> None:
        self.page = self.doc.new_page(width=self.w, height=self.h)
        grey = (0.45, 0.45, 0.45)
        self.page.insert_text((MARGIN, 30), f"{BANNER}  |  {self.header}", fontsize=7, color=grey)
        self.page.insert_text(
            (MARGIN, self.h - 25), f"{self.title}  -  Page {self.page_no}", fontsize=7, color=grey
        )
        self.page.draw_line((MARGIN, 36), (self.w - MARGIN, 36), color=grey, width=0.4)
        self.y = 60

    def ensure(self, needed: float) -> None:
        if self.page is None or self.y + needed > self.h - 50:
            self.new_page()

    def heading(self, text: str, level: int = 1) -> None:
        size = {1: 15, 2: 12, 3: 10.5}[level]
        if level == 1:
            self.new_page()
        self.ensure(size * 2.4)
        self.y += size * 0.6
        self.page.insert_text((MARGIN, self.y + size), text, fontsize=size, fontname="hebo")
        self.y += size * 1.8

    def para(self, text: str, size: float = 9.5) -> None:
        width = self.w - 2 * MARGIN
        line, lines = "", []
        for word in text.split():
            trial = f"{line} {word}".strip()
            if pymupdf.get_text_length(trial, fontsize=size) > width and line:
                lines.append(line)
                line = word
            else:
                line = trial
        if line:
            lines.append(line)
        for ln in lines:
            self.ensure(size * 1.5)
            self.page.insert_text((MARGIN, self.y + size), ln, fontsize=size)
            self.y += size * 1.45
        self.y += size * 0.6

    def table(
        self, headers: list[str], rows: list[list[Any]], widths: list[float], size: float = 8.5
    ) -> None:
        total = sum(widths)
        scale = (self.w - 2 * MARGIN) / total
        ws = [w * scale for w in widths]
        rh = size * 1.9

        def draw_row(cells: list[str], bold: bool = False) -> None:
            x = MARGIN
            for txt, w in zip(cells, ws, strict=True):
                self.page.draw_rect(pymupdf.Rect(x, self.y, x + w, self.y + rh), color=(0.6,) * 3, width=0.4)
                # shrink-to-fit (never truncate: the PDF must contain the full truth value)
                fs = size
                while fs > 5 and pymupdf.get_text_length(txt, fontsize=fs) > w - 6:
                    fs -= 0.25
                self.page.insert_text(
                    (x + 3, self.y + rh - size * 0.6), txt, fontsize=fs, fontname="hebo" if bold else "helv"
                )
                x += w
            self.y += rh

        self.ensure(rh * 3)
        draw_row(headers, bold=True)
        for row in rows:
            if self.y + rh > self.h - 50:
                self.new_page()
                draw_row(headers, bold=True)
            cells = []
            for c in row:
                if isinstance(c, S):
                    cells.append(c.fmt(self.v(c.slot, c.default, c.chainage)))
                else:
                    cells.append("" if c is None else str(c))
            draw_row(cells)
        self.y += size

    def save(self, out_dir: Path) -> int:
        self.doc.save(out_dir / self.filename, garbage=3, deflate=True)
        return len(self.doc)


# ---------------------------------------------------------------- filler text
_FILLER = [
    "The study was carried out in accordance with the Terms of Reference and the applicable "
    "Indian Roads Congress publications and MoRTH Specifications for Road and Bridge Works.",
    "Field data were collected by the survey teams and validated through sample re-checks at "
    "randomly selected locations along the corridor.",
    "The existing two-lane carriageway shows signs of distress in the form of ravelling, "
    "longitudinal cracking and edge breaks at several locations.",
    "Consultations were held with the Project Implementation Unit and local stakeholders to "
    "understand site constraints and community concerns.",
    "Drainage along the corridor is inadequate in built-up stretches where roadside drains are "
    "either silted or absent.",
    "The proposed improvement follows the existing alignment except where geometric deficiencies "
    "or ribbon development warrant realignment or a bypass.",
    "All levels are referred to the GTS benchmark network and were carried forward using "
    "differential GPS and digital levels.",
    "The recommendations of this chapter have been incorporated in the design drawings and in "
    "the bill of quantities.",
    "Road safety considerations have been integrated at the design stage, including provision of "
    "crash barriers at high embankments and approaches to structures.",
    "Material sources for borrow earth, aggregates and sand were identified within an economic "
    "lead and tested for suitability.",
]


class Filler:
    def __init__(self) -> None:
        self.rng = random.Random(SEED + 7)

    def text(self, sentences: int = 5) -> str:
        return " ".join(self.rng.choice(_FILLER) for _ in range(sentences))


def cr(x: float) -> str:
    return f"{x / 1e7:,.2f}"


TYPE_LABEL = {
    "major_bridge": "Major bridge",
    "minor_bridge": "Minor bridge",
    "box_culvert": "Box culvert",
    "vup": "Vehicular underpass (VUP)",
    "pup": "Pedestrian underpass (PUP)",
    "rob": "Road over bridge (ROB)",
}


# ---------------------------------------------------------------- BOQ workbook
def render_boq(t: dict, ctx: Ctx, out_dir: Path) -> list[dict]:
    """Writes boq.xlsx; returns the BOQ items *as rendered* (after overrides)."""
    wb = openpyxl.Workbook()
    abstract = wb.active
    abstract.title = "Abstract"
    rendered: list[dict] = []
    bold = Font(bold=True)
    bill_totals: dict[str, float] = {}
    for bill, title in t["bills"].items():
        ws = wb.create_sheet(f"Bill {bill}")
        ws.append([f"Bill No. {bill} - {title}"])
        ws["A1"].font = bold
        ws.append(["Item No.", "Description", "Unit", "Quantity", "Rate (Rs)", "Amount (Rs)"])
        for c in ws[2]:
            c.font = bold
        for item in (b for b in t["boq"] if b["bill"] == bill):
            r = ws.max_row + 1

            def loc(col: str, r: int = r, sheet: str = ws.title) -> dict:
                return {"doc": "boq.xlsx", "page": None, "cell": f"{sheet}!{col}{r}"}

            rate = ctx.value(f"boq.{item['item_no']}.rate", item["rate"], loc("E"))
            amount = ctx.value(f"boq.{item['item_no']}.amount", round(item["qty"] * rate, 2), loc("F"))
            ws.append([item["item_no"], item["description"], item["unit"], item["qty"], rate, amount])
            rendered.append({**item, "rate": rate, "amount": amount})
        total = round(sum(b["amount"] for b in rendered if b["bill"] == bill), 2)
        bill_totals[bill] = total
        ws.append(["", f"Total of Bill No. {bill}", "", "", "", total])
        ws.cell(ws.max_row, 2).font = bold
        ws.column_dimensions["B"].width = 60
        for col in "DEF":
            ws.column_dimensions[col].width = 16

    abstract.append([f"Abstract of Cost - {t['project']['short_name']}"])
    abstract["A1"].font = bold
    abstract.append(["Project length (km)", t["project"]["length_km"]])
    abstract.append([BANNER])
    abstract.append([])
    abstract.append(["Bill No.", "Description", "Amount (Rs)"])
    for bill, title in t["bills"].items():
        abstract.append([bill, title, bill_totals[bill]])
    abstract.append(["", "Total civil cost", round(sum(bill_totals.values()), 2)])
    abstract.column_dimensions["B"].width = 55
    abstract.column_dimensions["C"].width = 18
    wb.save(out_dir / "boq.xlsx")
    return rendered


def cost_heads(civil: float) -> list[tuple[str, float]]:
    crore = 1e7
    return [
        ("Civil construction cost", civil),
        ("Contingencies @ 2.8%", round(civil * 0.028, 2)),
        ("Supervision charges @ 3.0%", round(civil * 0.03, 2)),
        ("Escalation @ 5% p.a. for 2 years", round(civil * 0.1025, 2)),
        ("Utility shifting", 18.5 * crore),
        ("Land acquisition and R&R", 212.0 * crore),
        ("Pre-construction activities", 4.2 * crore),
    ]


# ---------------------------------------------------------------- Volume I: main report
def render_main_report(t: dict, ctx: Ctx, out_dir: Path, civil: float) -> int:
    p, x, tr, pv = t["project"], t["cross_section"], t["traffic"], t["pavement"]
    d = PdfDoc("vol1_main_report.pdf", "Volume I - Main Report", ctx, p["short_name"])
    f = Filler()
    heads = cost_heads(civil)
    tpc = round(sum(a for _, a in heads), 2)

    # cover
    d.new_page()
    d.y = 220
    d.para("DETAILED PROJECT REPORT", 20)
    d.para(p["name"], 13)
    d.para("VOLUME I - MAIN REPORT", 12)
    d.para(f"State: {p['state']}    Mode: {p['contract_mode']}", 10)
    d.para(f"Prepared by: {p['consultant']}", 10)
    d.para(BANNER + ". All names, places and figures are fictional and generated for software testing.", 9)

    chapters = [
        "Executive Summary",
        "1 Introduction",
        "2 Project Road and Existing Conditions",
        "3 Surveys and Investigations",
        "4 Traffic Surveys and Analysis",
        "5 Design Standards",
        "6 Alignment and Geometric Design",
        "7 Pavement Design",
        "8 Structures",
        "9 Junctions",
        "10 Road Safety",
        "11 Environment, Forest and Social Aspects",
        "12 Land Acquisition",
        "13 Cost Estimate",
        "14 Economic and Financial Analysis",
        "15 Conclusions and Recommendations",
    ]
    d.heading("Contents")
    for c in chapters:
        d.para(c)

    # Executive summary
    d.heading("Executive Summary")
    length = d.v("exec_summary.length_km", p["length_km"])
    d.para(
        f"The {p['short_name']} starts at {km(p['start_km'])} near Devgarh and ends at "
        f"{km(p['end_km'])} near Kanakpur, with a total length of {length} km. The project road is "
        f"proposed to be developed as a {p['lane_config']} on {p['contract_mode']} mode."
    )
    d.heading("Salient features", 2)
    d.table(
        ["Item", "Details"],
        [
            ["Project", p["name"]],
            ["National Highway", p["nh_number"]],
            ["State", p["state"]],
            ["Start chainage", km(p["start_km"])],
            ["End chainage", km(p["end_km"])],
            ["Project length (km)", S("exec_summary.length_km", p["length_km"])],
            ["Lane configuration", p["lane_config"]],
            ["Design speed (km/h)", "100 (plain), 80 (rolling)"],
            ["Total Project Cost (Rs crore)", S("exec_summary.tpc_cr", tpc, cr)],
            ["EIRR (%)", t["economics"]["eirr_pct"]],
        ],
        [1.2, 3],
    )
    d.heading("Summary of structures", 2)
    counts: dict[str, int] = {}
    for s in t["structures"]:
        counts[s["type"]] = counts.get(s["type"], 0) + 1
    d.table(
        ["Type of structure", "Number"],
        [[TYPE_LABEL[k], S(f"exec_summary.count.{k}", n)] for k, n in counts.items()],
        [3, 1],
    )

    # 1 Introduction
    d.heading("1 Introduction")
    d.para(
        f"The Ministry has entrusted the preparation of the Detailed Project Report for the "
        f"{p['name']}. This report presents the findings of surveys, investigations, design and "
        f"cost estimation carried out for the project. " + f.text(6)
    )
    d.heading("1.1 Scope of services", 2)
    d.para(f.text(8))

    # 2 Existing conditions
    d.heading("2 Project Road and Existing Conditions")
    d.para(f.text(10))
    d.table(
        ["From", "To", "Existing lanes", "Carriageway (m)", "Condition"],
        [
            [
                km(a),
                km(min(a + 5, p["end_km"])),
                "2",
                "7.0",
                random.Random(int(a)).choice(["Fair", "Poor", "Good"]),
            ]
            for a in range(0, 48, 5)
        ],
        [1, 1, 1, 1, 1],
    )
    d.para(f.text(8))

    # 3 Surveys
    d.heading("3 Surveys and Investigations")
    d.para(f.text(8))
    d.heading("3.4 Subgrade soil investigation", 2)
    d.para(
        "Subgrade samples were tested for soaked CBR at 4-day soaking. Detailed results are "
        "given in Volume II, Annexure 3. A summary is given below."
    )
    d.table(
        ["Sample", "Chainage", "Soil type", "Soaked CBR (%)"],
        [[s["id"], km(s["chainage"]), s["soil"], s["cbr"]] for s in t["soil_samples"]],
        [1, 1, 1, 1],
    )
    avg = round(sum(s["cbr"] for s in t["soil_samples"]) / len(t["soil_samples"]), 1)
    d.para(f"The average soaked CBR of the subgrade soil is {avg}%, which has been adopted for design.")

    # 4 Traffic
    d.heading("4 Traffic Surveys and Analysis")
    d.para(
        "Classified traffic volume counts were conducted for 7 days (24 hours) at three "
        "locations. Count sheets are in Volume II, Annexure 1. " + f.text(4)
    )
    d.table(
        ["Station", "Location", "Days", "AADT (vehicles)", "AADT (PCU)", "Survey period"],
        [
            [s["id"], km(s["location_km"]), s["days"], s["aadt_veh"], s["aadt_pcu"], s["survey_period"]]
            for s in tr["stations"]
        ],
        [0.8, 1, 0.6, 1.1, 1, 1.8],
    )
    d.para(
        f"Traffic growth rate of {tr['growth_rate'] * 100:.1f}% per annum has been adopted based on "
        f"the elasticity method. The number of commercial vehicles per day (both directions) in the "
        f"opening year {tr['opening_year']} is estimated as {tr['cvpd_design']} CVPD. Base year is "
        f"{tr['base_year']}."
    )
    d.para(f.text(6))

    # 5 Design standards
    d.heading("5 Design Standards")
    d.para(
        "The design standards adopted are as per the Manual of Specifications and Standards for "
        "Four Laning of National Highways (IRC:SP:84) and relevant IRC codes."
    )
    d.table(
        ["Parameter", "Adopted value"],
        [
            ["Design speed - plain terrain (km/h)", 100],
            ["Design speed - rolling terrain (km/h)", 80],
            ["Lane width (m)", x["lane_w"]],
            ["Carriageway width per direction (m)", S("design_standards.carriageway_w", x["carriageway_w"])],
            ["Paved shoulder width (m)", S("design_standards.paved_shoulder_w", x["paved_shoulder_w"])],
            ["Earthen shoulder width (m)", x["earthen_shoulder_w"]],
            ["Median width (m)", x["median_w"]],
            ["Right of way (m)", x["row_w"]],
            ["Ruling gradient - plain / rolling (%)", "2.5 / 3.3"],
            ["Vertical clearance at VUP (m)", 5.5],
        ],
        [3, 1.5],
    )
    d.heading("5.2 Homogeneous sections", 2)
    rows = []
    for s in t["segments"]:
        rows.append(
            [
                s["id"],
                S(
                    f"design_standards.segment.{s['id']}.from_km",
                    s["from_km"],
                    km,
                    (s["from_km"], s["to_km"]),
                ),
                S(f"design_standards.segment.{s['id']}.to_km", s["to_km"], km, (s["from_km"], s["to_km"])),
                s["terrain"].title(),
                s["design_speed"],
                "Bypass" if s["bypass"] else "Existing alignment",
            ]
        )
    d.table(["Section", "From", "To", "Terrain", "Design speed", "Remarks"], rows, [0.7, 1, 1, 1, 1, 1.5])

    # 6 Geometric design
    d.heading("6 Alignment and Geometric Design")
    d.para(f.text(6))
    d.heading("6.1 Horizontal curves", 2)
    d.table(
        ["Curve", "Chainage", "Radius (m)", "Superelevation", "Design speed (km/h)"],
        [
            [
                c["id"],
                km(c["chainage"]),
                S(f"curves.{c['id']}.radius_m", c["radius_m"], chainage=(c["chainage"], c["chainage"])),
                c["superelevation"],
                c["design_speed"],
            ]
            for c in t["curves"]
        ],
        [0.8, 1, 1, 1, 1.2],
    )
    d.heading("6.2 Vertical profile", 2)
    d.table(
        ["Grade", "From", "To", "Gradient (%)", "Terrain"],
        [
            [
                g["id"],
                km(g["from_km"]),
                km(g["to_km"]),
                S(f"grades.{g['id']}.gradient_pct", g["gradient_pct"], chainage=(g["from_km"], g["to_km"])),
                g["terrain"].title(),
            ]
            for g in t["grades"]
        ],
        [0.8, 1, 1, 1, 1],
    )

    # 7 Pavement
    d.heading("7 Pavement Design")
    code = d.v("pavement.code_ref", pv["code_ref"])
    d.para(
        f"The flexible pavement has been designed as per {code} for a design life of "
        f"{pv['design_life_yr']} years. " + f.text(3)
    )
    d.table(
        ["Design input", "Value"],
        [
            [
                "Commercial vehicles per day (opening year, both directions)",
                S("pavement.cvpd", tr["cvpd_design"]),
            ],
            ["Traffic growth rate (%)", tr["growth_rate"] * 100],
            ["Design life (years)", pv["design_life_yr"]],
            ["Vehicle damage factor (VDF)", tr["vdf"]],
            ["Lane distribution factor (LDF)", tr["ldf"]],
            ["Design traffic (msa)", S("pavement.design_msa_reported", pv["design_msa"])],
            ["Subgrade CBR (%)", S("pavement.cbr", pv["cbr"])],
            ["Design code", S("pavement.code_ref", pv["code_ref"])],
        ],
        [3, 1.4],
    )
    d.heading("7.3 Recommended pavement composition", 2)
    d.table(["Layer", "Thickness (mm)"], [[r_["layer"], r_["mm"]] for r_ in pv["layers"]], [3, 1])

    # 8 Structures
    d.heading("8 Structures")
    d.para(
        "The list of structures proposed along the project road is given below. General "
        "arrangement drawings are in Volume III. " + f.text(3)
    )
    rows = []
    for s in t["structures"]:
        ch = (s["chainage"], s["chainage"])
        d_ch = S(f"structures_list.{s['id']}.chainage", s["chainage"], km, ch)
        vc = (
            S(f"structures_list.{s['id']}.vertical_clearance_m", s["vertical_clearance_m"], chainage=ch)
            if s["vertical_clearance_m"]
            else "-"
        )
        rows.append([s["id"], TYPE_LABEL[s["type"]], d_ch, s["span_arrangement"], vc, s["proposal"]])
    d.table(
        ["ID", "Type", "Chainage", "Span arrangement", "Vert. clearance (m)", "Proposal"],
        rows,
        [0.7, 1.5, 1, 1.8, 1, 0.9],
    )

    # 9 Junctions
    d.heading("9 Junctions")
    d.para(f.text(6))
    d.table(
        ["Chainage", "Type", "Crossing road"],
        [
            [km(3.9), "At-grade (major)", "SH-21"],
            [km(21.6), "Grade-separated (VUP)", "MDR-14"],
            [km(41.1), "At-grade (minor)", "ODR to Mahua"],
        ],
        [1, 1.5, 2],
    )

    # 10 Road safety
    d.heading("10 Road Safety")
    d.para(
        "A road safety audit at the DPR stage has been carried out by an independent auditor. " + f.text(7)
    )

    # 11 Environment
    d.heading("11 Environment, Forest and Social Aspects")
    d.para(f.text(5))
    rows = []
    for c in t["clearances"]:
        ch = (c["from_km"], c["to_km"]) if c["from_km"] is not None else None
        status = (
            S("environment.forest_status_text", c["status"], chainage=ch)
            if c["type"].startswith("Forest")
            else c["status"]
        )
        rows.append(
            [c["type"], status, c["area_ha"] or "-", f"{km(c['from_km'])} - {km(c['to_km'])}" if ch else "-"]
        )
    d.table(["Clearance", "Status", "Area (ha)", "Stretch"], rows, [1.6, 2.2, 0.7, 1.6])
    d.para(
        f"A total of {t['trees_to_cut']} trees are proposed to be felled within the proposed ROW. "
        "Compensatory plantation at 1:10 is proposed."
    )

    # 12 Land acquisition
    d.heading("12 Land Acquisition")
    d.para(f.text(4))
    d.table(
        ["Village", "Notification stage", "Area (ha)", "Acquired (%)"],
        [[r_["village"], r_["stage"], r_["area_ha"], r_["acquired_pct"]] for r_ in t["land"]],
        [1.5, 1, 1, 1],
    )

    # 13 Cost
    d.heading("13 Cost Estimate")
    d.para(
        "The cost estimate is based on the bill of quantities (Volume IV, boq.xlsx) and the "
        "applicable Schedule of Rates. The abstract of the project cost is given below."
    )
    d.table(
        ["Head", "Amount (Rs crore)"],
        [[h, cr(a)] for h, a in heads] + [["Total Project Cost (TPC)", cr(tpc)]],
        [3, 1.2],
    )
    d.para(f"The civil cost works out to Rs {civil / 1e7 / p['length_km']:,.2f} crore per km.")

    # 14 Economics
    d.heading("14 Economic and Financial Analysis")
    e = t["economics"]
    d.para(
        f"The economic analysis has been carried out using a Total Project Cost of Rs {cr(tpc)} crore. "
        f"The EIRR works out to {e['eirr_pct']}% and the FIRR to {e['firr_pct']}%. NPV at 12% "
        f"discount rate is Rs {e['npv_cr']} crore. " + f.text(3)
    )
    d.table(
        ["Sensitivity case", "EIRR (%)"],
        [
            ["Base case", e["eirr_pct"]],
            ["Cost +15%", 15.9],
            ["Benefits -15%", 15.4],
            ["Cost +15% and benefits -15%", 13.7],
        ],
        [3, 1],
    )

    # 15 Conclusions
    d.heading("15 Conclusions and Recommendations")
    name = d.v("conclusions.project_name_text", p["short_name"])
    d.para(
        f"Based on the studies carried out, the improvement of the {name} to four lanes is "
        f"technically feasible and economically viable, and is recommended for implementation on "
        f"{p['contract_mode']} mode. " + f.text(4)
    )
    return d.save(out_dir)


# ---------------------------------------------------------------- Volume II: annexures
def render_annexures(t: dict, ctx: Ctx, out_dir: Path) -> int:
    d = PdfDoc("vol2_annexures.pdf", "Volume II - Annexures", ctx, t["project"]["short_name"])
    rng = random.Random(SEED + 11)
    d.heading("Annexure 1 - Classified Traffic Volume Count Sheets")
    cats = ["Car/Jeep", "Bus", "LCV", "2-axle truck", "3-axle truck", "MAV", "2W", "3W"]
    for st in t["traffic"]["stations"]:
        for day in range(1, 8):
            d.heading(f"Station {st['id']} ({km(st['location_km'])}) - Day {day}", 2)
            rows = []
            for hr in range(24):
                rows.append(
                    [f"{hr:02d}:00-{(hr + 1) % 24:02d}:00"]
                    + [rng.randrange(5, 140 if hr in range(7, 21) else 40) for _ in cats]
                )
            d.table(["Hour"] + cats, rows, [1.3] + [1] * len(cats), size=7.5)
            if d.y > d.h / 2:
                d.new_page()
    d.heading("Annexure 2 - Axle Load Survey Summary")
    d.table(
        ["Vehicle class", "Sample size", "VDF"],
        [["2-axle truck", 412, 3.1], ["3-axle truck", 356, 3.8], ["MAV", 298, 3.9], ["Bus", 120, 0.9]],
        [2, 1, 1],
    )
    d.para("The weighted average VDF adopted for design is 3.5.")
    d.heading("Annexure 3 - Subgrade Soil Test Results")
    for s in t["soil_samples"]:
        d.table(
            ["Sample", "Chainage", "Soil", "LL (%)", "PI (%)", "MDD (g/cc)", "OMC (%)", "Soaked CBR (%)"],
            [
                [
                    s["id"],
                    km(s["chainage"]),
                    s["soil"],
                    rng.randrange(28, 42),
                    rng.randrange(8, 18),
                    round(rng.uniform(1.75, 1.95), 2),
                    round(rng.uniform(10, 14), 1),
                    s["cbr"],
                ]
            ],
            [1] * 8,
            size=7.5,
        )
        d.para(rng.choice(_FILLER), 8)
    return d.save(out_dir)


# ---------------------------------------------------------------- Volume III: drawings
def _title_block(d: PdfDoc, lines: list[str]) -> None:
    x0, y0 = d.w - 380, d.h - 150
    d.page.draw_rect(pymupdf.Rect(x0, y0, d.w - 40, d.h - 40), color=(0, 0, 0), width=0.8)
    y = y0 + 16
    for i, ln in enumerate(lines):
        d.page.insert_text(
            (x0 + 8, y), ln, fontsize=10 if i == 0 else 8.5, fontname="hebo" if i == 0 else "helv"
        )
        y += 14


def render_drawings(t: dict, ctx: Ctx, out_dir: Path) -> int:
    p, x = t["project"], t["cross_section"]
    d = PdfDoc("vol3_drawings.pdf", "Volume III - Drawings", ctx, p["short_name"], size=A3L)
    rng = random.Random(SEED + 23)

    # Plan & profile, one sheet per km
    starts = [float(k) for k in range(int(p["start_km"]), int(p["end_km"]) + 1) if k < p["end_km"]]
    n = len(starts)
    for i, a in enumerate(starts, 1):
        b = min(a + 1, p["end_km"])
        d.new_page()
        if i == n:
            b = d.v("drawings.pp.last_sheet.end_km", b, chainage=(a, b))
        # plan
        pts = [pymupdf.Point(80 + j * 50, 200 + 30 * rng.uniform(-1, 1)) for j in range(21)]
        d.page.draw_polyline(pts, color=(0.1, 0.3, 0.6), width=2)
        d.page.insert_text((80, 120), "PLAN", fontsize=11, fontname="hebo")
        for s in t["structures"]:
            if a <= s["chainage"] < b:
                xx = 80 + (s["chainage"] - a) * 1000
                d.page.draw_line((xx, 170), (xx, 230), color=(0.7, 0.1, 0.1), width=1)
                d.page.insert_text((xx + 3, 165), f"{s['id']} @ {km(s['chainage'])}", fontsize=7)
        # profile
        d.page.insert_text((80, 330), "PROFILE", fontsize=11, fontname="hebo")
        prof = [pymupdf.Point(80 + j * 50, 480 - 60 * rng.uniform(0, 1)) for j in range(21)]
        d.page.draw_polyline(prof, color=(0.2, 0.2, 0.2), width=1.2)
        _title_block(
            d,
            [
                "PLAN AND PROFILE",
                p["short_name"],
                f"Drawing No. PP-{i:02d}",
                f"From {km(a)} to {km(b)}",
                f"Sheet {i} of {n}",
                BANNER,
            ],
        )

    # Typical cross sections
    tcs = [
        ("plain", "Typical cross section - 4-lane divided (plain terrain)", (0.0, 18.0)),
        ("bypass", "Typical cross section - 4-lane bypass", (18.0, 24.0)),
        ("rolling", "Typical cross section - 4-lane divided (rolling terrain)", (30.0, 48.6)),
    ]
    for i, (name, title, (a, b)) in enumerate(tcs, 1):
        d.new_page()
        cw = d.v(f"drawings.tcs.{name}.carriageway_w", x["carriageway_w"], chainage=(a, b))
        cx = d.w / 2
        d.page.draw_line((cx - 450, 380), (cx + 450, 380), color=(0, 0, 0), width=2)
        d.page.draw_rect(pymupdf.Rect(cx - 30, 360, cx + 30, 380), color=(0, 0, 0), width=1)
        labels = [
            f"Median {x['median_w']} m",
            f"Carriageway 2 x {cw} m",
            f"Paved shoulder {x['paved_shoulder_w']} m",
            f"Earthen shoulder {x['earthen_shoulder_w']} m",
            f"ROW {x['row_w']} m",
        ]
        for j, lab in enumerate(labels):
            d.page.insert_text((cx - 420, 440 + j * 18), lab, fontsize=10)
        _title_block(
            d,
            [
                title.upper(),
                p["short_name"],
                f"Drawing No. TCS-{i:02d}",
                f"Applicable: {km(a)} to {km(b)}",
                BANNER,
            ],
        )

    # GADs
    gad_types = {"major_bridge", "minor_bridge", "box_culvert", "vup", "pup", "rob"}
    for s in t["structures"]:
        if s["type"] not in gad_types:
            continue
        include = ctx.value(f"drawings.gad.{s['id']}.include", True, {"doc": d.filename, "page": None})
        if not include:
            continue
        d.new_page()
        ch = d.v(f"drawings.gad.{s['id']}.chainage", s["chainage"], chainage=(s["chainage"], s["chainage"]))
        d.page.draw_rect(pymupdf.Rect(200, 300, 900, 330), color=(0, 0, 0), width=1.5)
        spans = max(1, int(s["span_arrangement"].split(" x ")[0]) if " x " in s["span_arrangement"] else 1)
        for j in range(spans + 1):
            px = 200 + j * 700 / spans
            d.page.draw_rect(pymupdf.Rect(px - 6, 330, px + 6, 460), color=(0, 0, 0), width=1)
        lines = [
            "GENERAL ARRANGEMENT DRAWING",
            p["short_name"],
            f"Structure: {s['id']} ({TYPE_LABEL[s['type']]})",
            f"Chainage: {km(ch)}",
            f"Span arrangement: {s['span_arrangement']}",
        ]
        if s["vertical_clearance_m"]:
            lines.append(f"Vertical clearance: {s['vertical_clearance_m']} m")
        lines.append(BANNER)
        _title_block(d, lines)
    return d.save(out_dir)


# ---------------------------------------------------------------- scanned variant
def rasterize(src: Path, dst: Path, dpi: int = 110) -> None:
    """Image-only copy of a PDF (no text layer) to exercise the OCR path."""
    with pymupdf.open(src) as inp, pymupdf.open() as out:
        for page in inp:
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            np = out.new_page(width=page.rect.width, height=page.rect.height)
            np.insert_image(np.rect, stream=pix.tobytes("jpg", jpg_quality=70))
        out.save(dst, garbage=3, deflate=True)


def render_all(t: dict, overrides: dict[str, Any], out_dir: Path) -> tuple[Ctx, dict[str, int]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ctx = Ctx(overrides)
    boq = render_boq(t, ctx, out_dir)
    civil = round(sum(b["amount"] for b in boq), 2)
    pages = {
        "vol1_main_report.pdf": render_main_report(t, ctx, out_dir, civil),
        "vol2_annexures.pdf": render_annexures(t, ctx, out_dir),
        "vol3_drawings.pdf": render_drawings(t, ctx, out_dir),
    }
    return ctx, pages
