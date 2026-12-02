"""The documents a landlord sends with an enquiry, generated from the building's truth with the usual traps.

- Energy certificates state AN (usable area, about 1.25x living area), may be demand- or consumption-
  based, and may predate a later window or roof renewal.
- Gas bills are often in cubic metres, not kWh.
- Floor plans may show gross floor area instead of living area.
- Scans misread digits; photos show what is renewed and what heats the building.

Each document lists the fields it shows, the value as printed, the unit, and where (page or region),
so a reader can cite evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import settings
from rce.world.building import AN_PER_LIVING, Building, consumption, demand

FIELDS = [
    "year_built",
    "units",
    "floors",
    "living_area",
    "heating",
    "heating_age",
    "final_kwh_m2",
    "annual_kwh",
    "windows_done",
    "roof_done",
    "facade_done",
]
GROSS_PER_LIVING = 1.28


@dataclass
class Shown:
    value: Any
    unit: str
    where: str


@dataclass
class Document:
    id: str
    kind: str  # energy_certificate | utility_bills | floor_plan | photos
    quality: float  # 1 = clean digital file
    shows: dict[str, Shown] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)


def documents(b: Building, seed: int) -> list[Document]:
    s = settings().buildings["docs"]
    g = rng(seed, "docs", b.id)
    out: list[Document] = []
    q = lambda: float(g.uniform(*s["scan_quality"]))  # noqa: E731
    d = demand(b)
    if g.random() < s["energy_certificate"]:
        outdated = g.random() < s["certificate_outdated"] and any(b.done.values())
        believed = b
        if outdated:  # issued before the later renewal: the building looked worse then
            believed = Building(**{**b.__dict__, "done": {k: False for k in b.done}})
        demand_type = g.random() < s["certificate_demand_type"]
        if demand_type:
            val = float(demand(believed)["final_kwh_m2"]) * float(g.normal(1.0, 0.06))
        else:
            val = consumption(believed) / b.living_area * float(g.normal(1.0, 0.08))
        doc = Document(
            f"{b.id}-cert", "energy_certificate", q(), meta={"type": "demand" if demand_type else "consumption", "outdated": outdated}
        )
        doc.shows = {
            "year_built": Shown(b.year_built, "year", "p1 Baujahr Gebäude"),
            "units": Shown(b.units, "flats", "p1 Anzahl Wohnungen"),
            "living_area": Shown(round(b.living_area * AN_PER_LIVING), "m² AN", "p1 Gebäudenutzfläche (AN)"),
            "heating": Shown(b.heating, "carrier", "p1 Wesentliche Energieträger"),
            "final_kwh_m2": Shown(
                round(val / AN_PER_LIVING, 1), "kWh/(m²AN·a)", "p2 Endenergie" if demand_type else "p3 Endenergieverbrauch"
            ),
        }
        out.append(doc)
    if g.random() < s["utility_bills"]:
        m3 = b.heating == "gas" and g.random() < s["bills_in_m3"]
        years = []
        for _y in range(3):
            kwh = consumption(b) * float(g.normal(1.0, 0.07))
            years.append(round(kwh / settings().costs["energy"]["gas_kwh_per_m3"]) if m3 else round(kwh))
        doc = Document(f"{b.id}-bills", "utility_bills", q(), meta={"years": years})
        doc.shows = {
            "annual_kwh": Shown(round(float(np.mean(years))), "m³ gas" if m3 else "kWh", "bills 2023-2025 Verbrauch"),
            "heating": Shown("gas" if b.heating == "gas" else b.heating, "carrier", "bill header supplier"),
        }
        out.append(doc)
    if g.random() < s["floor_plan"]:
        gross = g.random() < s["floor_plan_gross_area"]
        doc = Document(f"{b.id}-plan", "floor_plan", q(), meta={"gross": gross})
        doc.shows = {
            "units": Shown(b.units, "flats", "plan legend Wohnungen"),
            "living_area": Shown(
                round(b.living_area * (GROSS_PER_LIVING if gross else 1.0)),
                "m² BGF" if gross else "m² Wohnfläche",
                "plan legend Flächenaufstellung",
            ),
        }
        out.append(doc)
    doc = Document(f"{b.id}-photos", "photos", 1.0)
    doc.shows = {
        "windows_done": Shown(b.done["windows"], "visible", "photo 2 windows"),
        "roof_done": Shown(b.done["roof"], "visible", "photo 3 roof"),
        "facade_done": Shown(b.done["facade"], "visible", "photo 1 facade"),
        "heating": Shown(b.heating if b.heating != "district" else "district", "nameplate", "photo 4 boiler room"),
        "heating_age": Shown(b.heating_age, "years", "photo 4 nameplate"),
        "floors": Shown(b.floors, "storeys", "photo 1 facade"),
    }
    out.append(doc)
    _ = d
    return out


def truth_fields(b: Building) -> dict[str, Any]:
    return {
        "year_built": b.year_built,
        "units": b.units,
        "floors": b.floors,
        "living_area": b.living_area,
        "heating": b.heating,
        "heating_age": b.heating_age,
        "final_kwh_m2": float(demand(b)["final_kwh_m2"]),
        "annual_kwh": consumption(b),
        "windows_done": b.done["windows"],
        "roof_done": b.done["roof"],
        "facade_done": b.done["facade"],
    }
