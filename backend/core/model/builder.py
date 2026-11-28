"""Build the Project Model from facts.

All facts are kept — consistency checks need disagreements. For each (key, entity) a *canonical*
fact is chosen by: no verification flags > section authority for that key > confidence > document
order. Typed records (segments, structures, ...) are views over canonical facts, each carrying the
indices of the facts it was built from.
"""

from __future__ import annotations

import bisect
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from core.extract.facts import Fact

# key prefix → sections in order of authority (first = most authoritative)
AUTHORITY: dict[str, list[str]] = {
    "project.": ["executive_summary", "introduction", "cover"],
    "design.": ["design_standards", "geometric_design"],
    "pavement.": ["pavement"],
    "traffic.": ["traffic"],
    "structure.": ["structures", "executive_summary"],
    "soil_sample.": ["annex_soil", "surveys"],
    "cost.": ["cost_estimate"],
}


def _authority(f: Fact) -> int:
    for prefix, order in AUTHORITY.items():
        if f.key.startswith(prefix):
            return order.index(f.section) if f.section in order else len(order)
    return 0


@dataclass
class ChainageItem:
    start: float
    end: float
    entity_type: str
    entity: str


@dataclass
class ProjectModel:
    facts: list[Fact]
    _by_key: dict[tuple[str, str | None], list[int]] = field(default_factory=dict)
    _index: list[ChainageItem] = field(default_factory=list)
    _starts: list[float] = field(default_factory=list)
    _pos: dict[int, int] = field(default_factory=dict)  # id(fact) -> index

    def index_of(self, f: Fact) -> int:
        return self._pos[id(f)]

    def canonical_indices(self) -> set[int]:
        return {self._pos[id(c)] for (k, e) in self._by_key if (c := self.canonical(k, e))}

    # ---------------------------------------------------------------- lookup
    def all(self, key: str, entity: str | None = None) -> list[Fact]:
        return [self.facts[i] for i in self._by_key.get((key, entity), [])]

    def canonical(self, key: str, entity: str | None = None) -> Fact | None:
        idx = self._by_key.get((key, entity), [])
        if not idx:
            return None
        best = min(
            idx,
            key=lambda i: (
                len(self.facts[i].flags) > 0,
                _authority(self.facts[i]),
                -self.facts[i].confidence,
                i,
            ),
        )
        return self.facts[best]

    def value(self, key: str, entity: str | None = None, *, default: Any = None) -> Any:
        f = self.canonical(key, entity)
        return f.value if f else default

    def keyed(self, key: str) -> dict[str, Fact]:
        """entity -> canonical fact, for every entity that has `key`."""
        out: dict[str, Fact] = {}
        for k, ent in self._by_key:
            if k == key and ent is not None and (c := self.canonical(k, ent)) is not None:
                out[ent] = c
        return out

    def entity_ids(self, entity_type: str) -> list[str]:
        seen: dict[str, None] = {}
        for f in self.facts:
            if f.entity is not None and f.key.startswith(entity_type + "."):
                seen.setdefault(f.entity, None)
        return list(seen)

    def entity(self, entity_type: str, entity: str) -> dict[str, Fact]:
        out: dict[str, Fact] = {}
        for (key, ent), _ in self._by_key.items():
            if ent == entity and key.startswith(entity_type + "."):
                c = self.canonical(key, ent)
                if c:
                    out[key.split(".", 1)[1]] = c
        return out

    def entities(self, entity_type: str) -> dict[str, dict[str, Fact]]:
        return {e: self.entity(entity_type, e) for e in self.entity_ids(entity_type)}

    # ---------------------------------------------------------------- chainage index
    def overlapping(self, start: float, end: float, entity_type: str | None = None) -> list[ChainageItem]:
        hi = bisect.bisect_right(self._starts, end)
        return [
            it
            for it in self._index[:hi]
            if it.end >= start and (entity_type is None or it.entity_type == entity_type)
        ]

    def at(self, km: float, entity_type: str | None = None) -> list[ChainageItem]:
        return self.overlapping(km, km, entity_type)

    # ---------------------------------------------------------------- typed records
    def records(self) -> dict[str, list[dict[str, Any]]]:
        """Rows for the typed DB tables. `fact_idx` = indices into self.facts."""
        out: dict[str, list[dict[str, Any]]] = defaultdict(list)

        def row(etype: str, ent: str, mapping: dict[str, str]) -> dict[str, Any] | None:
            e = self.entity(etype, ent)
            if not e:
                return None
            r: dict[str, Any] = {col: e[f].value for col, f in mapping.items() if f in e}
            r["fact_idx"] = [self.index_of(x) for x in e.values()]
            r["_entity"] = ent
            return r

        specs: list[tuple[str, str, dict[str, str]]] = [
            (
                "segments",
                "segment",
                {
                    "from_km": "from_km",
                    "to_km": "to_km",
                    "terrain": "terrain",
                    "design_speed": "design_speed",
                    "is_bypass": "bypass",
                },
            ),
            (
                "curves",
                "curve",
                {
                    "chainage": "chainage",
                    "radius_m": "radius_m",
                    "superelevation": "superelevation",
                    "design_speed": "design_speed",
                },
            ),
            ("grades", "grade", {"from_km": "from_km", "to_km": "to_km", "gradient_pct": "gradient_pct"}),
            (
                "structures",
                "structure",
                {
                    "type": "type",
                    "chainage": "chainage",
                    "span_arrangement": "span",
                    "vertical_clearance_m": "vertical_clearance_m",
                    "proposal": "proposal",
                },
            ),
            (
                "junctions",
                "junction",
                {"chainage": "chainage", "type": "type", "crossing_road": "crossing_road"},
            ),
            (
                "traffic_surveys",
                "station",
                {"location_km": "location_km", "days": "days", "aadt": "aadt_veh", "pcu": "aadt_pcu"},
            ),
            (
                "boq_items",
                "boq_item",
                {
                    "bill": "bill",
                    "description": "description",
                    "unit": "unit",
                    "qty": "qty",
                    "rate": "rate_rs",
                    "amount": "amount_rs",
                },
            ),
            ("cost_abstract", "cost_head", {"head": "head", "amount": "amount_cr"}),
            (
                "clearances",
                "clearance",
                {
                    "type": "type",
                    "status": "status",
                    "area_ha": "area_ha",
                    "chainage_from": "from_km",
                    "chainage_to": "to_km",
                },
            ),
            (
                "land_acquisition",
                "land",
                {"stage": "stage", "area_ha": "area_ha", "acquired_pct": "acquired_pct"},
            ),
        ]
        for table, etype, mapping in specs:
            for ent in self.entity_ids(etype):
                r = row(etype, ent, mapping)
                if r is None:
                    continue
                if table == "boq_items":
                    r["item_no"] = ent
                if table == "land_acquisition":
                    r["village"] = ent
                if table == "cost_abstract" and isinstance(r.get("amount"), int | float):
                    r["amount"] = float(r["amount"]) * 1e7  # crore → Rs
                if table == "segments":
                    r["carriageway_w"] = self.value("design.carriageway_w")
                    r["shoulder_w"] = self.value("design.paved_shoulder_w")
                    r["median_w"] = self.value("design.median_w")
                    r["row_w"] = self.value("design.row_w")
                    r["lane_config"] = self.value("project.lane_config")
                out[table].append(r)
        pv = {k: self.canonical(f"pavement.{k}") for k in ("design_life_yr", "design_msa", "cbr", "code_ref")}
        if any(pv.values()):
            out["pavement_designs"].append(
                {
                    "carriageway": "main",
                    "design_life_yr": pv["design_life_yr"].value if pv["design_life_yr"] else None,
                    "design_msa": pv["design_msa"].value if pv["design_msa"] else None,
                    "cbr": pv["cbr"].value if pv["cbr"] else None,
                    "code_ref": pv["code_ref"].value if pv["code_ref"] else None,
                    "layers": [
                        {"layer": e.get("name").value, "mm": e.get("thickness_mm").value}  # type: ignore[union-attr]
                        for e in self.entities("layer").values()
                        if "name" in e and "thickness_mm" in e
                    ],
                    "fact_idx": [self.index_of(f) for f in pv.values() if f],
                }
            )
        return dict(out)


def build_model(facts: list[Fact]) -> ProjectModel:
    m = ProjectModel(facts)
    by_key: dict[tuple[str, str | None], list[int]] = defaultdict(list)
    for i, f in enumerate(facts):
        by_key[(f.key, f.entity)].append(i)
    m._by_key = dict(by_key)
    m._pos = {id(f): i for i, f in enumerate(facts)}
    items: dict[tuple[str, str], ChainageItem] = {}
    for f in facts:
        if f.entity is None or f.chainage_from is None:
            continue
        etype = f.key.split(".", 1)[0]
        k = (etype, f.entity)
        end = f.chainage_to if f.chainage_to is not None else f.chainage_from
        if k not in items:
            items[k] = ChainageItem(f.chainage_from, end, etype, f.entity)
    m._index = sorted(items.values(), key=lambda it: (it.start, it.end))
    m._starts = [it.start for it in m._index]
    return m
