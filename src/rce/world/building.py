"""Multi-family buildings with their own truth, and a simple monthly-balance style heat model.

The model is deliberately simple (transmission and ventilation losses, gains, hot water, system
efficiency), in the spirit of a DIN V 18599 quick estimate. It is the same model for every design, so
designs differ only in the inputs they believe and the costs and rules they apply.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import settings

MEASURES = ["facade", "roof", "basement", "windows", "heat_pump"]
ENVELOPE = ["facade", "roof", "basement", "windows"]
CLASSES = [("A+", 30), ("A", 50), ("B", 75), ("C", 100), ("D", 130), ("E", 160), ("F", 200), ("G", 250), ("H", math.inf)]
HEATING_DEGREE_KKH = 84.0  # kilo-kelvin-hours a year, German average
AN_PER_LIVING = 1.25  # energy certificates state the building's usable area AN, not living area


@dataclass
class Building:
    """What is true about a building. Designs only ever see documents about it."""

    id: str
    region: str
    year_built: int
    age_class: str
    units: int
    floors: int
    living_area: float
    heating: str  # gas | oil | district
    heating_age: int
    rent_eur_m2: float
    done: dict[str, bool] = field(default_factory=dict)  # parts renewed before
    hidden_cost: float = 1.0  # access, scaffolding, condition
    occupant_factor: float = 1.0  # tenants' behaviour beyond the prebound effect

    @property
    def footprint(self) -> float:
        return self.living_area / self.floors / 0.8

    def areas(self) -> dict[str, float]:
        perimeter = 4.4 * math.sqrt(self.footprint)
        windows = 0.18 * self.living_area
        return {
            "facade": max(perimeter * self.floors * 2.9 - windows, 50.0),
            "roof": self.footprint * 1.1,
            "basement": self.footprint,
            "windows": windows,
        }

    def u_values(self, applied: tuple[str, ...] = ()) -> dict[str, float]:
        b = settings().buildings
        costs = settings().costs["measures"]
        u = dict(b["age_classes"][self.age_class]["u"])
        for part in ENVELOPE:
            if self.done.get(part):
                u[part] = b["renewed_u"][part]
            if part in applied:
                u[part] = costs[part]["u_after"]
        return u


def heat_need(b: Building, applied: tuple[str, ...] = ()) -> dict[str, float]:
    """Useful heat for space heating and hot water (kWh/year), and the peak load (kW)."""
    areas, u = b.areas(), b.u_values(applied)
    temp_factor = {"facade": 1.0, "roof": 1.0, "basement": 0.6, "windows": 1.0}  # ground side loses less
    h_t = sum(u[p] * areas[p] * temp_factor[p] for p in ENVELOPE)
    h_v = 0.34 * 0.5 * b.living_area * 2.6
    space = max((h_t + h_v) * HEATING_DEGREE_KKH - 30.0 * b.living_area, 12.0 * b.living_area)
    water = 20.0 * b.living_area
    return {"space": space, "water": water, "peak_kw": (h_t + h_v) * 32 / 1000 * 1.1 + b.units * 0.4}


def system(b: Building, applied: tuple[str, ...]) -> str:
    return "heat_pump" if "heat_pump" in applied else b.heating


def spf(space_kwh_m2: float) -> float:
    """Seasonal performance factor of an air-to-water heat pump: better when the building needs less heat."""
    return 2.2 + 1.3 * float(np.clip((170 - space_kwh_m2) / 110, 0, 1))


def demand(b: Building, applied: tuple[str, ...] = ()) -> dict[str, Any]:
    """Calculated final energy (kWh/year and per m²), as an energy consultant would state it."""
    need = heat_need(b, applied)
    sysname = system(b, applied)
    total = need["space"] + need["water"]
    if sysname == "heat_pump":
        f = spf(need["space"] / b.living_area)
        final = total / f
    else:
        eff = {"gas": 0.9 if b.heating_age < 10 else 0.84, "oil": 0.82, "district": 0.95}[sysname]
        f = 0.0
        final = total / eff
    return {
        "final_kwh": final,
        "final_kwh_m2": final / b.living_area,
        "space_kwh_m2": need["space"] / b.living_area,
        "spf": f,
        "peak_kw": need["peak_kw"],
        "system": sysname,
    }


def prebound(final_kwh_m2: float) -> float:
    """Measured consumption of inefficient buildings is well below the calculated demand (the prebound effect)."""
    return float(np.clip(1.25 - 0.0029 * final_kwh_m2, 0.55, 1.05))


def consumption(b: Building, applied: tuple[str, ...] = ()) -> float:
    """What the building really uses (kWh/year)."""
    d = demand(b, applied)
    return float(d["final_kwh"]) * prebound(float(d["final_kwh_m2"])) * b.occupant_factor


def energy_class(kwh_m2: float) -> str:
    """Class on the certificate's scale, which is per m² of AN (usable area), from kWh per m² of living area."""
    kwh_m2 = kwh_m2 / AN_PER_LIVING
    for name, upper in CLASSES:
        if kwh_m2 < upper:
            return name
    return "H"


def class_index(kwh_m2: float) -> int:
    return [c for c, _ in CLASSES].index(energy_class(kwh_m2))


def packages(b: Building) -> list[tuple[str, ...]]:
    """Every combination of measures not already done (the empty package means: do nothing)."""
    open_ = [m for m in MEASURES if not b.done.get(m)]
    if b.heating == "district":
        open_ = [m for m in open_ if m != "heat_pump"]
    out: list[tuple[str, ...]] = []
    for k in range(len(open_) + 1):
        out += list(itertools.combinations(open_, k))
    return out


def quantities(b: Building, applied: tuple[str, ...]) -> dict[str, float]:
    """Quantity per measure: m² for envelope parts, kW for the heat pump (sized after the envelope work)."""
    a = b.areas()
    q = {m: a[m] for m in ENVELOPE if m in applied}
    if "heat_pump" in applied:
        q["heat_pump"] = heat_need(b, applied)["peak_kw"]
    return q


def table_cost(b: Building, measure: str, qty: float, region: bool = True) -> float:
    c = settings().costs
    m = c["measures"][measure]
    base = m["eur_base"] + m["eur_per_kw"] * qty if measure == "heat_pump" else m["eur_per_m2"] * qty
    return float(base * (c["regional_factor"][b.region] if region else 1.0))


def structural_factor(b: Building) -> float:
    """The part of a building's cost level that its features explain (height, age, region)."""
    age_bonus = {"1919-1948": 0.12, "1949-1957": 0.06, "1958-1968": 0.0, "1969-1978": -0.02, "1979-1994": -0.05}[b.age_class]
    return 1.0 + 0.035 * (b.floors - 3) + age_bonus + (0.04 if b.units > 16 else 0.0)


def true_costs(b: Building, applied: tuple[str, ...], seed: int) -> dict[str, float]:
    """What each measure really costs for this building (hidden from every design)."""
    noise = float(settings().costs["true_cost_noise"])
    out = {}
    for m, q in quantities(b, applied).items():
        g = rng(seed, "truecost", b.id, m)
        out[m] = table_cost(b, m, q) * structural_factor(b) * b.hidden_cost * float(np.exp(g.normal(0, noise)))
    return out


def build_portfolio(seed: int) -> list[Building]:
    s = settings().buildings
    g = rng(seed, "portfolio")
    classes = list(s["age_classes"])
    shares = np.array([s["age_classes"][c]["share"] for c in classes], float)
    regions = list(s["regions"])
    rshares = np.array([s["regions"][r] for r in regions], float)
    heats = list(s["heating"])
    hshares = np.array([s["heating"][h] for h in heats], float)
    out = []
    for i in range(int(s["buildings_per_seed"])):
        ac = classes[int(g.choice(len(classes), p=shares / shares.sum()))]
        y0, y1 = s["age_classes"][ac]["years"]
        units = int(g.integers(s["units"][0], s["units"][1] + 1))
        floors = int(np.clip(round(units / g.uniform(2, 4)), s["floors"][0], s["floors"][1]))
        b = Building(
            id=f"B{seed:02d}-{i:03d}",
            region=regions[int(g.choice(len(regions), p=rshares / rshares.sum()))],
            year_built=int(g.integers(y0, y1 + 1)),
            age_class=ac,
            units=units,
            floors=floors,
            living_area=round(units * float(g.uniform(*s["flat_m2"])), 0),
            heating=heats[int(g.choice(len(heats), p=hshares / hshares.sum()))],
            heating_age=int(g.integers(*s["heating_age"])),
            rent_eur_m2=round(float(g.uniform(*s["rent_eur_m2"])), 2),
            done={p: bool(g.random() < s["already_done"][p]) for p in ENVELOPE},
            hidden_cost=float(g.uniform(*s["hidden_cost_factor"])),
            occupant_factor=float(g.uniform(0.85, 1.05)),
        )
        out.append(b)
    return out


def describe(b: Building) -> dict[str, Any]:
    d = demand(b)
    return {
        "id": b.id,
        "region": b.region,
        "year_built": b.year_built,
        "units": b.units,
        "living_area": b.living_area,
        "heating": b.heating,
        "final_kwh_m2": round(float(d["final_kwh_m2"]), 1),
        "class": energy_class(float(d["final_kwh_m2"])),
    }


def with_fields(b: Building, **kw: Any) -> Building:
    return replace(b, **kw)
