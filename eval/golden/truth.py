"""Clean ground-truth model of the synthetic golden DPR.

Fictional project: four-laning of the Devgarh - Kanakpur section of NH-1099 (48.6 km).
Every value here is internally consistent and code-compliant (per our default thresholds), so a
correct system should raise no Major/Critical findings on the *clean* variant.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
SEED = 1099


def km(x: float) -> str:
    m = round(x * 1000)
    return f"km {m // 1000}+{m % 1000:03d}"


def design_msa(cvpd: float, growth: float, years: int, ldf: float, vdf: float) -> float:
    """IRC:37 cumulative standard axles (msa) = 365*[(1+r)^n - 1]/r * A * D * F / 1e6."""
    return 365 * (((1 + growth) ** years - 1) / growth) * cvpd * ldf * vdf / 1e6


def build_truth() -> dict[str, Any]:
    rng = random.Random(SEED)
    start, end = 0.0, 48.6

    project = {
        "name": "Four-laning of Devgarh - Kanakpur Section of NH-1099 (km 0+000 to km 48+600)",
        "short_name": "Devgarh - Kanakpur Section of NH-1099",
        "nh_number": "NH-1099",
        "state": "Madhya Pradesh",
        "start_km": start,
        "end_km": end,
        "length_km": round(end - start, 3),
        "lane_config": "4-lane divided carriageway with paved shoulders",
        "contract_mode": "EPC",
        "consultant": "Synthetic Consultants Pvt. Ltd. (fictional)",
    }

    cross = {
        "lane_w": 3.5,
        "carriageway_w": 7.0,  # per direction
        "paved_shoulder_w": 1.5,
        "earthen_shoulder_w": 2.0,
        "median_w": 4.5,
        "row_w": 60.0,
    }

    segments = [
        {"id": "S1", "from_km": 0.0, "to_km": 12.5, "terrain": "plain", "design_speed": 100, "bypass": False},
        {
            "id": "S2",
            "from_km": 12.5,
            "to_km": 18.0,
            "terrain": "plain",
            "design_speed": 100,
            "bypass": False,
        },
        {"id": "S3", "from_km": 18.0, "to_km": 24.0, "terrain": "plain", "design_speed": 100, "bypass": True},
        {
            "id": "S4",
            "from_km": 24.0,
            "to_km": 30.0,
            "terrain": "plain",
            "design_speed": 100,
            "bypass": False,
        },
        {
            "id": "S5",
            "from_km": 30.0,
            "to_km": 48.6,
            "terrain": "rolling",
            "design_speed": 80,
            "bypass": False,
        },
    ]

    def terrain_at(x: float) -> dict:
        return next(s for s in segments if s["from_km"] <= x < s["to_km"] or x == end)

    curve_km = [3.2, 7.8, 11.4, 15.9, 19.2, 22.7, 26.1, 33.5, 38.4, 42.0, 45.3, 47.6]
    curves = []
    for i, c in enumerate(curve_km, 1):
        seg = terrain_at(c)
        lo, hi = (450, 1200) if seg["terrain"] == "plain" else (260, 600)
        curves.append(
            {
                "id": f"C-{i:02d}",
                "chainage": c,
                "radius_m": rng.randrange(lo, hi, 10),
                "superelevation": round(rng.uniform(0.04, 0.07), 3),
                "design_speed": seg["design_speed"],
                "terrain": seg["terrain"],
            }
        )

    grades = []
    x, i = start, 1
    while x < end - 1e-9:
        to = min(round(x + 2.0, 3), end)
        seg = terrain_at(x)
        hi = 1.8 if seg["terrain"] == "plain" else 2.8
        sign = 1 if i % 2 else -1
        grades.append(
            {
                "id": f"V-{i:02d}",
                "from_km": x,
                "to_km": to,
                "gradient_pct": round(sign * rng.uniform(0.3, hi), 2),
                "terrain": seg["terrain"],
            }
        )
        x, i = to, i + 1

    structures: list[dict] = []
    used: set[float] = set()

    def pick_ch(lo: float, hi: float) -> float:
        while True:
            c = round(rng.uniform(lo, hi), 3)
            if all(abs(c - u) > 0.3 for u in used) and all(abs(c - k) > 0.3 for k in curve_km):
                used.add(c)
                return c

    def add(kind: str, prefix: str, n: int, spans: list[str], length: list[float], clearance=None):
        for j in range(1, n + 1):
            idx = rng.randrange(len(spans))
            structures.append(
                {
                    "id": f"{prefix}-{j}" if prefix != "CUL" else f"CUL-{j:02d}",
                    "type": kind,
                    "chainage": pick_ch(start + 0.4, end - 0.4),
                    "span_arrangement": spans[idx],
                    "total_length_m": length[idx],
                    "vertical_clearance_m": clearance,
                    "proposal": rng.choice(["new", "reconstruct"]) if kind != "ROB" else "new",
                }
            )

    # fixed chainages for a few structures used by defects/tests
    used.update({9.35, 27.4})
    structures.append(
        {
            "id": "MJB-1",
            "type": "major_bridge",
            "chainage": 9.35,
            "span_arrangement": "6 x 30.0 m",
            "total_length_m": 180.0,
            "vertical_clearance_m": None,
            "proposal": "new",
        }
    )
    structures.append(
        {
            "id": "MJB-2",
            "type": "major_bridge",
            "chainage": pick_ch(31, 35),
            "span_arrangement": "7 x 25.0 m",
            "total_length_m": 175.0,
            "vertical_clearance_m": None,
            "proposal": "new",
        }
    )
    add("minor_bridge", "MNB", 8, ["1 x 15.0 m", "2 x 15.0 m", "3 x 12.0 m"], [15.0, 30.0, 36.0])
    add("box_culvert", "CUL", 24, ["1 x 2.0 x 2.0 m", "1 x 3.0 x 3.0 m"], [32.0, 32.0])
    add("vup", "VUP", 3, ["1 x 20.0 m"], [20.0], clearance=5.5)
    add("pup", "PUP", 2, ["1 x 12.0 m"], [12.0], clearance=3.5)
    structures.append(
        {
            "id": "ROB-1",
            "type": "rob",
            "chainage": 27.4,
            "span_arrangement": "1 x 36.0 m + approach spans 4 x 30.0 m",
            "total_length_m": 156.0,
            "vertical_clearance_m": 6.525,
            "proposal": "new",
        }
    )
    structures.sort(key=lambda s: s["chainage"])

    stations = []
    for sid, loc in (("TC-1", 6.0), ("TC-2", 21.0), ("TC-3", 40.0)):
        aadt = rng.randrange(14500, 17500, 10)
        stations.append(
            {
                "id": sid,
                "location_km": loc,
                "days": 7,
                "aadt_veh": aadt,
                "aadt_pcu": round(aadt * 1.42),
                "survey_period": "02-02-2026 to 08-02-2026",
            }
        )

    traffic = {
        "stations": stations,
        "base_year": 2026,
        "opening_year": 2029,
        "growth_rate": 0.05,
        "cvpd_design": 4200,  # commercial vehicles/day, both directions, opening year
        "vdf": 3.5,
        "ldf": 0.75,
    }

    msa = design_msa(traffic["cvpd_design"], traffic["growth_rate"], 20, traffic["ldf"], traffic["vdf"])
    pavement = {
        "design_life_yr": 20,
        "design_msa": round(msa, 1),
        "cbr": 8.0,
        "code_ref": "IRC:37-2018",
        "layers": [
            {"layer": "Bituminous Concrete (BC)", "mm": 50},
            {"layer": "Dense Bituminous Macadam (DBM)", "mm": 130},
            {"layer": "Wet Mix Macadam (WMM)", "mm": 250},
            {"layer": "Granular Sub-base (GSB)", "mm": 200},
            {"layer": "Subgrade (CBR 8%)", "mm": 500},
        ],
    }

    soil_samples = [
        {
            "id": f"SS-{i:02d}",
            "chainage": round(1.0 + i * 3.8, 1),
            "cbr": round(rng.uniform(7.2, 8.8), 1),
            "soil": rng.choice(["CI", "SC", "SM", "CL"]),
        }
        for i in range(12)
    ]
    # make the mean exactly 8.0 so the design CBR is supported
    diff = 8.0 * len(soil_samples) - sum(s["cbr"] for s in soil_samples)
    soil_samples[0]["cbr"] = round(soil_samples[0]["cbr"] + diff, 1)

    sor = yaml.safe_load((ROOT / "kb" / "sor_synthetic.yaml").read_text())["items"]
    L = project["length_km"] * 1000
    pav_area = L * 2 * (cross["carriageway_w"] + cross["paved_shoulder_w"])
    by_type = {
        t: [s for s in structures if s["type"] == t]
        for t in ("major_bridge", "minor_bridge", "box_culvert", "vup", "pup", "rob")
    }
    deck = lambda t, w: sum(s["total_length_m"] for s in by_type[t]) * w  # noqa: E731
    qty = {
        "1.01": round(project["length_km"] * cross["row_w"] / 10, 2),
        "1.02": 1850,
        "1.03": 3420,
        "2.01": 1945000,
        "2.02": round(pav_area * 0.5),
        "2.03": 186000,
        "3.01": round(pav_area * 0.2),
        "3.02": round(pav_area * 0.25),
        "4.01": round(pav_area),
        "4.02": round(pav_area * 2),
        "4.03": round(pav_area * 0.13),
        "4.04": round(pav_area * 0.05),
        "5.01": round(sum(s["total_length_m"] for s in by_type["box_culvert"])),
        "6.01": round(deck("major_bridge", 25.0)),
        "6.02": round(deck("minor_bridge", 25.0)),
        "6.03": round(deck("vup", 30.0)),
        "6.04": round(deck("pup", 30.0)),
        "6.05": round(deck("rob", 25.0)),
        "7.01": round(L * 2),
        "7.02": 18500,
        "8.01": 22000,
        "8.02": 58000,
        "8.03": 640,
    }
    bills = {
        "1": "Site Clearance and Dismantling",
        "2": "Earthwork",
        "3": "Granular Sub-base and Base",
        "4": "Bituminous Courses",
        "5": "Culverts",
        "6": "Bridges and Grade-separated Structures",
        "7": "Drainage and Protection Works",
        "8": "Traffic Signs, Markings and Road Furniture",
    }
    boq = []
    for item_no, q in qty.items():
        s = sor[item_no]
        rate = round(s["rate"] * rng.uniform(0.96, 1.04), 0)
        boq.append(
            {
                "bill": item_no.split(".")[0],
                "item_no": item_no,
                "description": s["desc"],
                "unit": s["unit"],
                "qty": q,
                "rate": rate,
                "amount": round(q * rate, 2),
            }
        )

    civil = round(sum(b["amount"] for b in boq), 2)
    cr = 1e7
    heads = [
        ("Civil construction cost", civil),
        ("Contingencies @ 2.8%", round(civil * 0.028, 2)),
        ("Supervision charges @ 3.0%", round(civil * 0.03, 2)),
        ("Escalation @ 5% p.a. for 2 years", round(civil * 0.1025, 2)),
        ("Utility shifting", 18.5 * cr),
        ("Land acquisition and R&R", 212.0 * cr),
        ("Pre-construction activities", 4.2 * cr),
    ]
    tpc = round(sum(a for _, a in heads), 2)

    clearances = [
        {
            "type": "Forest diversion (FC Act)",
            "status": "Stage-I approval obtained",
            "area_ha": 4.25,
            "from_km": 36.2,
            "to_km": 37.0,
        },
        {
            "type": "Wildlife clearance",
            "status": "Not applicable - no protected area within 10 km",
            "area_ha": None,
            "from_km": None,
            "to_km": None,
        },
        {
            "type": "Environmental clearance",
            "status": "Not required as per applicability check",
            "area_ha": None,
            "from_km": None,
            "to_km": None,
        },
        {
            "type": "CRZ clearance",
            "status": "Not applicable",
            "area_ha": None,
            "from_km": None,
            "to_km": None,
        },
        {
            "type": "Railway GAD approval (ROB-1)",
            "status": "GAD approved by Railways",
            "area_ha": None,
            "from_km": 27.4,
            "to_km": 27.4,
        },
        {
            "type": "Utility shifting",
            "status": "Estimates obtained from utility owners",
            "area_ha": None,
            "from_km": None,
            "to_km": None,
        },
    ]
    villages = [
        "Devgarh",
        "Ratanpura",
        "Kheri",
        "Barkhera",
        "Sonpur",
        "Mahua",
        "Jamuniya",
        "Pipalkhedi",
        "Bhatpura",
        "Nayagaon",
        "Rampura Kalan",
        "Kanakpur",
    ]
    land = [
        {
            "village": v,
            "stage": rng.choice(["3A", "3D", "3G"]),
            "area_ha": round(rng.uniform(8, 32), 2),
            "acquired_pct": round(rng.uniform(70, 100), 1),
        }
        for v in villages
    ]

    return {
        "meta": {"synthetic": True, "seed": SEED},
        "project": project,
        "cross_section": cross,
        "segments": segments,
        "curves": curves,
        "grades": grades,
        "structures": structures,
        "traffic": traffic,
        "pavement": pavement,
        "soil_samples": soil_samples,
        "bills": bills,
        "boq": boq,
        "sor": {k: v["rate"] for k, v in sor.items()},
        "cost": {"heads": [{"head": h, "amount": a} for h, a in heads], "civil": civil, "tpc": tpc},
        "economics": {"eirr_pct": 17.8, "firr_pct": 11.2, "npv_cr": 412.6},
        "clearances": clearances,
        "land": land,
        "trees_to_cut": 3420,
    }
