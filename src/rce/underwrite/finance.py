"""The investment case for one package: subsidy, modernisation rent increase, CO2 cost split, value uplift.

Every design calls the same function. They differ in the building they believe, the costs they
expect and the rule set they apply (current rule book, or what a model remembers from before the
July 2026 reform).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from rce.core.settings import settings
from rce.world.building import ENVELOPE, Building, class_index, consumption, demand

FUEL_PRICE = {"gas": "gas_eur_kwh", "oil": "oil_eur_kwh", "district": "district_eur_kwh", "heat_pump": "heat_pump_eur_kwh"}


def rules(kind: str = "current") -> dict[str, Any]:
    """The current rule book, or the outdated set a model trained before the reform tends to apply."""
    r = settings().rules
    if kind == "current":
        return r
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in r.items()}
    old = r["outdated"]
    out["subsidy"]["envelope_eligible_per_unit_isfp"] = old["envelope_eligible_per_unit"]
    out["subsidy"]["heating_eligible_per_unit"] = old["heating_eligible_per_unit"]
    out["subsidy"]["heating_rate_landlord"] = old["heating_rate_landlord"]
    out["modernisation_rent"]["heat_pump_min_spf"] = old["heat_pump_min_spf"]
    return out


def per_unit_cap(units: int, tiers: list[float]) -> float:
    first, mid, rest = tiers
    return first + mid * max(0, min(units, 6) - 1) + rest * max(0, units - 6)


def co2_landlord_share(kg_m2: float, r: dict[str, Any]) -> float:
    for upper, share in r["co2_split_tiers"]:
        if kg_m2 < float(upper):
            return float(share)
    return 0.95


@dataclass
class Case:
    package: tuple[str, ...]
    capex: float
    subsidy: float
    rent_increase_year: float  # collectible modernisation rent increase a year
    landlord_co2_saving_year: float
    value_uplift: float
    npv: float
    classes_gained: int
    class_after: str
    tenant_warm_rent_change_month: float
    final_kwh_m2_after: float
    spf: float
    costs: dict[str, float] = field(default_factory=dict)


def evaluate(
    b: Building,
    package: tuple[str, ...],
    costs: dict[str, float],
    rule_set: dict[str, Any],
    use_consumption: bool = True,
    consumption_scale: float | None = None,
) -> Case:
    """Landlord's case for a package. `use_consumption` bases energy on measured use (the truth, or a model
    calibrated on bills); otherwise on calculated demand. `consumption_scale` is a design's calibration of
    measured over calculated use."""
    c = settings().costs
    fin = c["finance"]
    sub, rent = rule_set["subsidy"], rule_set["modernisation_rent"]
    before, after = demand(b), demand(b, package)

    def use(applied: tuple[str, ...], d: dict[str, float]) -> float:
        if consumption_scale is not None:
            return float(d["final_kwh"]) * consumption_scale
        return consumption(b, applied) if use_consumption else float(d["final_kwh"])

    use_before, use_after = use((), before), use(package, after)
    sys_before, sys_after = str(before["system"]), str(after["system"])
    env_costs = {m: v for m, v in costs.items() if m in ENVELOPE}
    hp_cost = costs.get("heat_pump", 0.0)
    capex = sum(costs.values())

    # subsidy (BEG EM): envelope capped per building, iSFP bonus on insulation only; heat pump separately
    env_total = sum(env_costs.values())
    caps = sub["envelope_eligible_per_unit_isfp"] if sub["assume_isfp"] else sub["envelope_eligible_per_unit"]
    eligible = min(env_total, per_unit_cap(b.units, caps))
    scale = eligible / env_total if env_total else 0.0
    insulation = sum(v for m, v in env_costs.items() if m != "windows" or sub["isfp_bonus_windows"])
    env_subsidy = eligible * sub["envelope_rate"] + (insulation * scale * sub["isfp_bonus"] if sub["assume_isfp"] else 0.0)
    hp_subsidy = min(hp_cost, per_unit_cap(b.units, sub["heating_eligible_per_unit"])) * sub["heating_rate_landlord"]
    subsidy = env_subsidy + hp_subsidy

    # modernisation rent increase (§559 envelope, §559e heating), capped per m² over six years
    measures = c["measures"]
    env_base = sum(v * (1 - measures[m]["maintenance_share"]) for m, v in env_costs.items()) - env_subsidy
    rent_env = max(env_base, 0.0) * rent["envelope_rate"]
    rent_hp = 0.0
    if hp_cost:
        rent_hp = max(hp_cost * (1 - measures["heat_pump"]["maintenance_share"]) - hp_subsidy, 0.0) * rent["heating_rate"]
        rent_hp = min(rent_hp, rent["heating_cap_eur_m2"] * 12 * b.living_area)
        if b.year_built < 1996 and float(after["spf"]) < rent["heat_pump_min_spf"]:
            rent_hp *= rent["heat_pump_low_spf_factor"]
    cap = rent["cap_eur_m2_6y_low_rent"] if b.rent_eur_m2 < rent["low_rent_threshold"] else rent["cap_eur_m2_6y"]
    rent_increase = min(rent_env + rent_hp, cap * 12 * b.living_area)

    # CO2: landlord's share of the CO2 price under the stepped model (none after a heat pump)
    co2 = c["energy"]["co2_kg_kwh"]
    price_t = rule_set["co2_price_eur_t"]

    def landlord_co2(sysname: str, kwh: float) -> float:
        kg = kwh * co2[sysname]
        return co2_landlord_share(kg / b.living_area, rule_set) * kg / 1000 * price_t

    co2_saving = landlord_co2(sys_before, use_before) - landlord_co2(sys_after, use_after)

    # energy cost for tenants (they pay the bill, minus the landlord's CO2 share)
    price = c["energy"]
    bill_before = use_before * price[FUEL_PRICE[sys_before]]
    bill_after = use_after * price[FUEL_PRICE[sys_after]]
    tenant_change = (rent_increase - (bill_before - bill_after)) / 12
    # what the landlord can actually collect: tenants object to (or leave over) increases far above their savings
    collectible = min(rent_increase, max(bill_before - bill_after, 0.0) + fin["warm_rent_tolerance_eur_m2"] * 12 * b.living_area)

    gained = max(class_index(float(before["final_kwh_m2"])) - class_index(float(after["final_kwh_m2"])), 0)
    uplift = gained * fin["value_uplift_per_class"] * fin["value_eur_m2"] * b.living_area
    annuity = sum(1 / (1 + fin["discount_rate"]) ** t for t in range(1, int(fin["years"]) + 1))
    npv = -capex + subsidy + (collectible + co2_saving) * annuity + uplift
    from rce.world.building import energy_class

    return Case(
        package,
        capex,
        subsidy,
        collectible,
        co2_saving,
        uplift,
        npv,
        gained,
        energy_class(float(after["final_kwh_m2"])),
        tenant_change,
        float(after["final_kwh_m2"]),
        float(after["spf"]),
        dict(costs),
    )
