"""Table specs and label/value entries for DPR tables. Patterns are lower-case regexes on headers."""

from __future__ import annotations

from core.extract.tables import KV, Col, TableSpec

ANY_REPORT = None  # no section restriction

STRUCT_ID = r"[A-Z]{2,5}[- ]?\d{1,3}[A-Z]?"

TABLE_SPECS: list[TableSpec] = [
    TableSpec(
        "segment",
        {
            "id": Col([r"^(homogeneous )?section$", r"^(sub-?)?stretch$", r"^hs\b", r"^section no"]),
            "from_km": Col([r"^from\b", r"^start"], "km", required=True),
            "to_km": Col([r"^to\b", r"^end"], "km", required=True),
            "terrain": Col([r"terrain"], "lower", required=True),
            "design_speed": Col([r"design speed", r"speed"], "num"),
            "bypass": Col([r"remark", r"alignment", r"type"], "bypass"),
        },
        sections={"design_standards", "geometric_design", "executive_summary"},
        id_field="id",
        id_pattern=r"[A-Z]{0,3}-?\d{1,3}[A-Z]?",
        chainage=("from_km", "to_km"),
    ),
    TableSpec(
        "curve",
        {
            "id": Col([r"^curve", r"^(h\.?i\.?p|ip|hip)\b", r"^no\.?$"]),
            "chainage": Col([r"chainage", r"^location", r"^km\b"], "km", required=True),
            "radius_m": Col([r"radius"], "num", required=True),
            "superelevation": Col([r"super", r"^e\b"], "num"),
            "design_speed": Col([r"speed"], "num"),
        },
        sections={"geometric_design", "design_standards"},
        id_field="id",
        id_pattern=r"[A-Z]{1,4}-?\d{1,4}",
        chainage="chainage",
    ),
    TableSpec(
        "grade",
        {
            "id": Col([r"^grade$", r"^(vpi|vip|pvi|no\.?)$"]),
            "from_km": Col([r"^from\b", r"^start"], "km", required=True),
            "to_km": Col([r"^to\b", r"^end"], "km", required=True),
            "gradient_pct": Col([r"gradient", r"slope", r"grade\s*\(%\)"], "num", required=True),
            "terrain": Col([r"terrain"], "lower"),
        },
        sections={"geometric_design", "design_standards"},
        id_field="id",
        id_pattern=r"[A-Z]{1,4}-?\d{1,4}",
        chainage=("from_km", "to_km"),
    ),
    TableSpec(
        "structure",
        {
            "id": Col([r"^(id|str(ucture)?\.?\s*(no|id)|bridge no|culvert no|sl\.? no)\b"], required=True),
            "type": Col([r"^type", r"structure type"], "lower", required=True),
            "chainage": Col([r"chainage", r"^location", r"^km\b"], "km", required=True),
            "span": Col([r"span"], "span"),
            "vertical_clearance_m": Col([r"vert", r"clearance"], "optnum"),
            "proposal": Col([r"proposal", r"proposed", r"treatment", r"remark"], "lower"),
        },
        sections={"structures", "executive_summary"},
        id_field="id",
        id_pattern=STRUCT_ID,
        chainage="chainage",
    ),
    TableSpec(
        "station",
        {
            "id": Col([r"^station", r"^(count )?location id", r"^tc\b"]),
            "location_km": Col([r"location", r"chainage"], "km", required=True),
            "days": Col([r"days", r"duration"], "int"),
            "aadt_veh": Col([r"aadt.*veh", r"vehicles"], "num"),
            "aadt_pcu": Col([r"pcu"], "num", required=True),
        },
        sections={"traffic", "executive_summary"},
        id_field="id",
        id_pattern=r"[A-Z]{1,4}-?\d{1,3}",
        chainage="location_km",
    ),
    TableSpec(
        "soil_sample",
        {
            "id": Col([r"^sample", r"^(bh|tp|test pit|pit|borehole)\b"]),
            "chainage": Col([r"chainage", r"^location"], "km", required=True),
            "cbr": Col([r"cbr"], "num", required=True),
            "soil": Col([r"^soil", r"classification"], "text"),
        },
        sections={"surveys", "annex_soil", "pavement"},
        id_field="id",
        id_pattern=r"[A-Z]{1,4}-?\d{1,3}",
        chainage="chainage",
    ),
    TableSpec(
        "clearance",
        {
            "type": Col([r"clearance", r"approval", r"^item"], "text", required=True),
            "status": Col([r"status"], "text", required=True),
            "area_ha": Col([r"area"], "optnum"),
            "stretch": Col([r"stretch", r"chainage", r"location"], "kmrange"),
        },
        sections={"environment", "executive_summary"},
        chainage=("from_km", "to_km"),
    ),
    TableSpec(
        "land",
        {
            "village": Col([r"village"], "text", required=True),
            "stage": Col([r"stage", r"notification"], "text"),
            "area_ha": Col([r"area"], "num", required=True),
            "acquired_pct": Col([r"acquir", r"possession"], "num"),
        },
        sections={"land_acquisition"},
        id_field="village",
    ),
    TableSpec(
        "layer",
        {
            "name": Col([r"^layer", r"course", r"material"], "text", required=True),
            "thickness_mm": Col([r"thick"], "num", required=True),
        },
        sections={"pavement"},
    ),
    TableSpec(
        "cost_head",
        {
            "head": Col(
                [r"^head", r"^item", r"description", r"component", r"particular"], "text", required=True
            ),
            "amount_cr": Col([r"amount", r"cost"], "num", required=True),
        },
        sections={"cost_estimate"},
    ),
    TableSpec(
        "junction",
        {
            "chainage": Col([r"chainage", r"location"], "km", required=True),
            "type": Col([r"type"], "lower", required=True),
            "crossing_road": Col([r"crossing", r"road", r"name"], "text"),
        },
        sections={"junctions"},
        chainage="chainage",
    ),
]

_ES = {"executive_summary", "introduction", "cover"}
_DS = {"design_standards", "geometric_design"}
_PV = {"pavement"}

KV_SPECS: list[KV] = [
    KV("project.name", [r"^(name of )?(the )?project$", r"^project name"], "text", _ES),
    KV("project.nh_number", [r"^national highway", r"^nh\.?( no\.?)?$"], "text", _ES),
    KV("project.state", [r"^state"], "text", _ES),
    KV("project.start_km", [r"start(ing)? (chainage|point)", r"^from chainage"], "km", _ES),
    KV("project.end_km", [r"end(ing)? (chainage|point)"], "km", _ES),
    KV("project.length_km", [r"(project|total) length", r"^length"], "num", _ES, "km"),
    KV("project.lane_config", [r"lane config", r"configuration"], "text", _ES),
    KV(
        "project.contract_mode",
        [r"mode of (implementation|execution|contract)", r"contract mode"],
        "text",
        _ES,
    ),
    KV("project.tpc_cr", [r"total project cost", r"^tpc"], "num", _ES, "Rs crore"),
    KV("project.eirr_pct", [r"^eirr"], "num", _ES, "%"),
    # structure counts (summary tables)
    KV("structures.count.major_bridge", [r"major bridge"], "int", _ES | {"structures"}),
    KV("structures.count.minor_bridge", [r"minor bridge"], "int", _ES | {"structures"}),
    KV("structures.count.box_culvert", [r"culvert"], "int", _ES | {"structures"}),
    KV("structures.count.vup", [r"vehicular underpass", r"\bvup\b"], "int", _ES | {"structures"}),
    KV("structures.count.pup", [r"pedestrian underpass", r"\bpup\b"], "int", _ES | {"structures"}),
    KV("structures.count.rob", [r"road over bridge", r"\brob\b"], "int", _ES | {"structures"}),
    KV("structures.count.flyover", [r"flyover"], "int", _ES | {"structures"}),
    # design standards
    KV("design.design_speed.plain", [r"design speed.*plain"], "num", _DS, "km/h"),
    KV("design.design_speed.rolling", [r"design speed.*rolling"], "num", _DS, "km/h"),
    KV("design.design_speed.mountainous", [r"design speed.*mountain"], "num", _DS, "km/h"),
    KV("design.lane_w", [r"lane width"], "num", _DS, "m"),
    KV("design.carriageway_w", [r"carriageway width", r"width of carriageway"], "num", _DS, "m"),
    KV("design.paved_shoulder_w", [r"paved shoulder"], "num", _DS, "m"),
    KV("design.earthen_shoulder_w", [r"earthen shoulder", r"granular shoulder"], "num", _DS, "m"),
    KV("design.median_w", [r"median"], "num", _DS, "m"),
    KV("design.row_w", [r"right of way", r"^row\b"], "num", _DS, "m"),
    KV("design.ruling_gradient", [r"ruling gradient"], "text", _DS),
    KV("design.vup_clearance_m", [r"vertical clearance.*(vup|underpass)"], "num", _DS, "m"),
    # pavement design inputs
    KV("pavement.cvpd", [r"commercial vehicles", r"\bcvpd\b"], "num", _PV),
    KV("pavement.growth_rate_pct", [r"growth"], "num", _PV, "%"),
    KV("pavement.design_life_yr", [r"design life"], "int", _PV, "years"),
    KV("pavement.vdf", [r"\bvdf\b", r"vehicle damage"], "num", _PV),
    KV("pavement.ldf", [r"\bldf\b", r"lane distribution"], "num", _PV),
    KV(
        "pavement.design_msa",
        [r"design traffic", r"\bmsa\b", r"cumulative standard axles"],
        "num",
        _PV,
        "msa",
    ),
    KV("pavement.cbr", [r"\bcbr\b"], "num", _PV, "%"),
    KV("pavement.code_ref", [r"design code", r"^code", r"design method"], "text", _PV),
]
