"""One portfolio under every design, scored against the truth.

Designs
- status_quo: an energy consultant visits (10 working days, a fee), reads the building well, prices with
  a €/m² spreadsheet, and bases savings on calculated demand.
- llm_alone: one strong multimodal call reads all documents and recommends a package. No evidence rule,
  no unit handling in code, costs from the model's own estimate, rules as it remembers them.
- engine: the case agent (evidence-cited reading, cross-checks, strong re-read, review, document
  requests, bill calibration, cost model, current rule book).
- ablations: the engine without one part at a time.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from rce.agent.case import CaseAgent, Options, normalise
from rce.core.rng import rng
from rce.core.settings import settings
from rce.extract.simulated import PLAUSIBLE, SimulatedModel
from rce.quotes.check import check, llm_alone_check, make_quote
from rce.quotes.check import score as qscore
from rce.quotes.check import summarise as qsummary
from rce.underwrite.costmodel import CostModel
from rce.underwrite.finance import Case, evaluate, rules
from rce.world.building import Building, build_portfolio, describe, energy_class, packages, quantities, table_cost, true_costs
from rce.world.documents import FIELDS, documents, truth_fields

ABLATIONS = {
    "no_cross_checks": Options(cross_checks=False),
    "no_evidence_rule": Options(evidence_rule=False),
    "no_cost_model": Options(cost_model=False),
    "no_bill_calibration": Options(bill_calibration=False),
    "fast_model_only": Options(escalate_strong=False),
    "rules_from_model_memory": Options(rule_set="outdated"),
}
DESIGNS = ["status_quo", "llm_alone", "engine", *ABLATIONS]


@dataclass
class Decision:
    package: tuple[str, ...]
    predicted: Case
    believed: dict[str, Any]
    hallucinated: int
    model_eur: float
    other_eur: float
    hours: float
    reviews: int = 0
    requests: int = 0
    band: tuple[float, float] | None = None
    estimated: int = 0
    building: Building | None = None


def status_quo(b: Building, seed: int) -> Decision:
    c = settings().costs
    g = rng(seed, "consultant", b.id)
    err = c["consultant"]["field_error"]
    seen = Building(**{**b.__dict__, "living_area": b.living_area * float(g.normal(1, err)), "occupant_factor": 1.0})
    rot = c["rule_of_thumb_eur_m2"]

    def cost(p: tuple[str, ...]) -> dict[str, float]:
        return {m: rot[m] * seen.living_area for m in p}

    cases = [evaluate(seen, p, cost(p), rules(), use_consumption=False) for p in packages(seen)]
    best = max(cases, key=lambda x: x.npv)
    believed = truth_fields(b) | {"living_area": seen.living_area}
    days = c["consultant"]["working_days"]
    return Decision(best.package, best, believed, 0, 0.0, float(c["consultant"]["eur_per_building"]), days * 24 * 7 / 5)


def llm_alone(b: Building, docs: list[Any], seed: int) -> Decision:
    m = settings().models
    model = SimulatedModel(seed, evidence_rule=False)
    g = rng(seed, "llm_alone", b.id)
    got: dict[str, Any] = {}
    eur = secs = 0.0
    shown = set()
    for d in docs:
        shown |= set(d.shows)
        rs, call = model.read(d, "strong", FIELDS)
        eur += call.eur
        secs += call.seconds
        for r in rs:
            if r.field in got:
                continue
            v = r.value
            naive = (
                (r.field == "living_area" and ("AN" in r.unit or "BGF" in r.unit) and g.random() < m["reads_gross_as_living"])
                or (r.field == "annual_kwh" and "m³" in r.unit and g.random() < m["reads_m3_as_kwh"])
                or (r.field == "final_kwh_m2" and g.random() < 0.5)
            )
            got[r.field] = v if naive else normalise(r)
    for f in FIELDS:  # asked for a complete answer, the model fills gaps
        if f not in got:
            got[f] = PLAUSIBLE[f](g)
    truth = truth_fields(b)
    halluc = sum(1 for f in FIELDS if f not in shown and _wrong(got[f], truth[f]))
    year = int(min(max(int(got["year_built"]), 1919), 1994))
    ac = next(k for k, c in settings().buildings["age_classes"].items() if c["years"][0] <= year <= c["years"][1])
    seen = Building(
        id=b.id,
        region=b.region,
        year_built=year,
        age_class=ac,
        units=max(round(float(got["units"])), 1),
        floors=max(round(float(got["floors"])), 1),
        living_area=max(float(got["living_area"]), 100.0),
        heating=str(got["heating"]),
        heating_age=int(got["heating_age"]),
        rent_eur_m2=b.rent_eur_m2,
        done={"windows": bool(got["windows_done"]), "roof": bool(got["roof_done"]), "facade": bool(got["facade_done"]), "basement": False},
    )
    spread = m["llm_alone"]["cost_guess_spread"]

    def cost(p: tuple[str, ...]) -> dict[str, float]:
        return {
            k: table_cost(seen, k, q, region=False) * float(np.exp(rng(seed, "guess", b.id, k).normal(0, spread)))
            for k, q in quantities(seen, p).items()
        }

    cases = sorted((evaluate(seen, p, cost(p), rules("outdated"), use_consumption=False) for p in packages(seen)), key=lambda x: -x.npv)
    pick = cases[0] if g.random() < m["llm_alone"]["picks_best_package"] or len(cases) < 3 else cases[int(g.integers(1, 3))]
    return Decision(pick.package, pick, got, halluc, eur + 0.02, 0.0, (secs + 30) / 3600)


def engine(b: Building, docs: list[Any], seed: int, costs: CostModel, opts: Options) -> Decision:
    agent = CaseAgent(SimulatedModel(seed, evidence_rule=opts.evidence_rule), costs, seed, opts)
    truth = truth_fields(b)
    r = agent.run(b, docs, truth)
    shown = set().union(*(d.shows for d in docs))
    believed = {f: v.value for f, v in r.values.items()}
    halluc = sum(1 for f, v in r.values.items() if f not in shown and v.status in ("read", "checked") and _wrong(v.value, truth[f]))
    band = None
    if r.cost_band:
        band = (sum(lo for lo, _ in r.cost_band.values()), sum(hi for _, hi in r.cost_band.values()))
    review_eur = r.reviews * settings().models["human_review_minutes"] / 60 * 60.0
    return Decision(
        r.best.package,
        r.best,
        believed,
        halluc,
        r.trace.eur,
        review_eur,
        r.hours_to_estimate,
        r.reviews,
        r.requests,
        band,
        sum(1 for v in r.values.values() if v.status == "estimated"),
        r.building,
    )


def _wrong(v: Any, t: Any) -> bool:
    if isinstance(t, (bool, str)):
        return bool(v != t)
    return abs(float(v) - float(t)) > 0.1 * max(abs(float(t)), 1.0)


def run_portfolio(seed: int, limit: int | None = None) -> dict[str, Any]:
    portfolio = build_portfolio(seed)[:limit]
    costs = CostModel(seed)
    current = rules()
    rows: dict[str, list[dict[str, Any]]] = {d: [] for d in DESIGNS}
    story = None
    quotes: dict[str, list[dict[str, Any]]] = {"no_check": [], "llm_alone": [], "engine": []}
    for b in portfolio:
        docs = documents(b, seed)
        truth = truth_fields(b)
        true_cases = {p: evaluate(b, p, true_costs(b, p, seed), current) for p in packages(b)}
        best_true = max(true_cases.values(), key=lambda c: c.npv)
        decisions = {
            "status_quo": status_quo(b, seed),
            "llm_alone": llm_alone(b, docs, seed),
            "engine": engine(b, docs, seed, costs, Options()),
        }
        for name, opts in ABLATIONS.items():
            decisions[name] = engine(b, docs, seed, costs, opts)
        for name, d in decisions.items():
            p = d.package if d.package in true_cases else ()
            t = true_cases[p]
            fields_ok = [not _wrong(d.believed[f], truth[f]) for f in FIELDS if f in d.believed]
            rows[name].append(
                {
                    "building": b.id,
                    "package": list(d.package),
                    "regret": best_true.npv - t.npv,
                    "best_npv": best_true.npv,
                    "npv": t.npv,
                    "npv_pred": d.predicted.npv,
                    "capex_pred": d.predicted.capex,
                    "capex_true": t.capex,
                    "subsidy_pred": d.predicted.subsidy,
                    "subsidy_true": t.subsidy,
                    "rent_pred": d.predicted.rent_increase_year,
                    "rent_true": t.rent_increase_year,
                    "field_accuracy": float(np.mean(fields_ok)) if fields_ok else 0.0,
                    "hallucinated": d.hallucinated,
                    "model_eur": d.model_eur,
                    "other_eur": d.other_eur,
                    "hours": d.hours,
                    "reviews": d.reviews,
                    "requests": d.requests,
                    "in_band": (d.band[0] <= t.capex <= d.band[1]) if d.band and d.package else None,
                    "estimated": d.estimated,
                    "class_before": energy_class(truth["final_kwh_m2"]),
                    "class_after_true": t.class_after,
                    "warm_rent_err": abs(d.predicted.tenant_warm_rent_change_month - t.tenant_warm_rent_change_month) / b.living_area,
                }
            )
        eng = decisions["engine"]
        if eng.package and eng.building is not None:
            q = make_quote(b, eng.package, true_costs(b, eng.package, seed), seed, 0)
            quotes["engine"].append(qscore(q, check(q, eng.building, costs)))
            quotes["llm_alone"].append(qscore(q, llm_alone_check(q, seed)))
            quotes["no_check"].append(qscore(q, []))
        if story is None and len(docs) == 4 and decisions["llm_alone"].package != decisions["engine"].package:
            story = _story(b, docs, decisions, true_cases, best_true)
    return {
        "seed": seed,
        "buildings": len(portfolio),
        "history_projects": costs.n,
        "rows": rows,
        "story": story,
        "quotes": {k: qsummary(v) for k, v in quotes.items()},
        "portfolio": [describe(b) for b in portfolio[:5]],
    }


def _story(
    b: Building, docs: list[Any], decisions: dict[str, Decision], true_cases: dict[tuple[str, ...], Case], best: Case
) -> dict[str, Any]:
    truth = truth_fields(b)
    out: dict[str, Any] = {
        "building": describe(b),
        "truth": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in truth.items()},
        "documents": [
            {
                "id": d.id,
                "kind": d.kind,
                "meta": d.meta,
                "shows": {k: {"value": s.value, "unit": s.unit, "where": s.where} for k, s in d.shows.items()},
            }
            for d in docs
        ],
        "best_true": {"package": list(best.package), "npv": best.npv, "class_after": best.class_after},
        "designs": {},
    }
    for name in ("status_quo", "llm_alone", "engine"):
        d = decisions[name]
        t = true_cases.get(d.package, true_cases[()])
        out["designs"][name] = {
            "package": list(d.package),
            "believed": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in d.believed.items()},
            "predicted_capex": d.predicted.capex,
            "true_capex": t.capex,
            "predicted_npv": d.predicted.npv,
            "true_npv": t.npv,
            "class_after": t.class_after,
            "hours": d.hours,
            "hallucinated": d.hallucinated,
        }
    return out
