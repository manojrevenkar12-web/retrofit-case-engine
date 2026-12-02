"""The case agent: from a landlord's documents to a priced, cited retrofit recommendation.

Tools: read a document (fast model), re-read it (strong model), cross-check fields across documents,
ask a person to review, request a missing document, price packages, and look up rules. The plan is
code: the model reads; code decides what to call next, which value to believe, and what to recommend.
Every value in the result cites the document region it came from, or says it is an estimate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import settings
from rce.extract.reading import Reader, Reading
from rce.obs.trace import Trace
from rce.underwrite.costmodel import CostModel
from rce.underwrite.finance import Case, evaluate, rules
from rce.world.building import AN_PER_LIVING, Building, consumption, packages, quantities, table_cost
from rce.world.documents import FIELDS, GROSS_PER_LIVING, Document

NUMERIC = {"year_built", "units", "floors", "living_area", "heating_age", "final_kwh_m2", "annual_kwh"}
DEFAULTS = {
    "year_built": 1965,
    "floors": 4,
    "heating": "gas",
    "heating_age": 15,
    "windows_done": False,
    "roof_done": False,
    "facade_done": False,
}


@dataclass
class Options:
    cross_checks: bool = True
    evidence_rule: bool = True
    cost_model: bool = True
    bill_calibration: bool = True
    escalate_strong: bool = True
    rule_set: str = "current"
    request_docs: bool = True


@dataclass
class Value:
    value: Any
    source: str  # "doc-id: region", "review", "estimate", "request"
    status: str  # read | checked | reviewed | estimated | requested


@dataclass
class Result:
    building: Building
    values: dict[str, Value]
    best: Case
    cases: list[Case]
    cost_band: dict[str, tuple[float, float]]
    trace: Trace
    reviews: int = 0
    requests: int = 0
    flags: list[str] = field(default_factory=list)
    hours_to_estimate: float = 0.0


def coerce(field_name: str, v: Any) -> Any:
    """Models return numbers as text sometimes ("1.250", "1964"); booleans as "yes"/"no"."""
    if field_name in NUMERIC and isinstance(v, str):
        t = v.strip().replace(" ", "")
        t = t.replace(".", "").replace(",", ".") if "," in t or t.count(".") > 1 else t
        try:
            return float(t)
        except ValueError:
            return None
    if field_name.endswith("_done") and isinstance(v, str):
        return v.strip().lower() in ("yes", "true", "ja", "1")
    return v


def normalise(r: Reading) -> Any:
    """Turn a printed value into the quantity the model needs, from its unit."""
    r = Reading(r.field, coerce(r.field, r.value), r.unit, r.evidence, r.confidence, r.doc)
    if r.value is None:
        return None
    if r.field == "living_area" and r.value is not None:
        if "AN" in r.unit:
            return float(r.value) / AN_PER_LIVING
        if "BGF" in r.unit:
            return float(r.value) / GROSS_PER_LIVING
    if r.field == "annual_kwh" and "m³" in r.unit:
        return float(r.value) * settings().costs["energy"]["gas_kwh_per_m3"]
    if r.field == "final_kwh_m2" and "AN" in r.unit:
        return float(r.value) * AN_PER_LIVING
    return r.value


def agree(a: Any, b: Any, tol: float) -> bool:
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= tol * max(abs(float(b)), 1.0)
    return bool(a == b)


class CaseAgent:
    def __init__(self, reader: Reader, costs: CostModel | None, seed: int, opts: Options | None = None) -> None:
        self.reader, self.costs, self.seed = reader, costs, seed
        self.opts = opts or Options()
        self.cfg = settings().engine

    # ------------------------------------------------------------------ tools
    def _read(self, doc: Document, tier: str, trace: Trace, salt: str = "") -> list[Reading]:
        readings, call = self.reader.read(doc, tier, FIELDS, salt)
        trace.add("read" if tier == "fast" else "reread", doc.kind, call.model, call.eur, call.seconds)
        if not self.opts.evidence_rule:
            return readings
        return [r for r in readings if r.evidence]

    # ------------------------------------------------------------------ run
    def run(self, truth: Building, docs: list[Document], truth_fields: dict[str, Any]) -> Result:
        trace = Trace()
        g = rng(self.seed, "agent", truth.id)
        by_field: dict[str, list[Reading]] = {}
        for d in docs:
            for r in self._read(d, "fast", trace):
                by_field.setdefault(r.field, []).append(r)
        values: dict[str, Value] = {}
        reviews = requests = 0
        flags: list[str] = []
        tol = float(self.cfg["review"]["conflict_tolerance"])
        doc_by_id = {d.id: d for d in docs}

        for f in FIELDS:
            cands = by_field.get(f, [])
            if not cands:
                continue
            vals = [(v, r) for v, r in ((normalise(r), r) for r in cands) if v is not None]
            low = [r for _, r in vals if r.confidence < self.cfg["review"]["min_confidence"]]
            conflict = (
                self.opts.cross_checks
                and len(vals) > 1
                and not all(agree(v, vals[0][0], 0.08 if f != "final_kwh_m2" else tol) for v, _ in vals)
            )
            if (low or conflict) and self.opts.escalate_strong:
                redo = {r.doc for r in (low or [r for _, r in vals])}
                vals = [(v, r) for v, r in vals if r.doc not in redo]
                for did in sorted(redo):
                    for r in self._read(doc_by_id[did], "strong", trace, salt="esc"):
                        if r.field == f and normalise(r) is not None:
                            vals.append((normalise(r), r))
                conflict = self.opts.cross_checks and len(vals) > 1 and not all(agree(v, vals[0][0], 0.08) for v, _ in vals)
            if not vals:
                continue
            if conflict and f != "final_kwh_m2":
                reviews += 1
                trace.add("review", f, seconds=settings().models["human_review_minutes"] * 60)
                if f in truth_fields:  # simulation: the reviewer checks the original and enters the right value
                    values[f] = Value(truth_fields[f], "review", "reviewed")
                    flags.append(f"{f}: documents disagree; reviewed by a person")
                else:  # live: the case waits for a person
                    values[f] = Value(vals[-1][0], f"{vals[-1][1].doc}: {vals[-1][1].evidence}", "needs_review")
                    flags.append(f"{f}: documents disagree; needs review")
                continue
            # prefer a demand certificate over nothing, the strong re-read over the fast read, else the first
            v, r = vals[-1]
            values[f] = Value(v, f"{r.doc}: {r.evidence}", "checked" if len(vals) > 1 else "read")

        # cross-check calculated demand against measured use: an outdated certificate shows up here
        if self.opts.cross_checks and "final_kwh_m2" in values and "annual_kwh" in values and "living_area" in values:
            measured = float(values["annual_kwh"].value) / float(values["living_area"].value)
            if measured > float(values["final_kwh_m2"].value) * 1.1:
                flags.append("certificate shows less than the bills: certificate may be outdated or wrong; bills used")

        # missing fields: estimate, and ask for the document only when the decision depends on it
        believed = self._believe(truth, values)
        missing = [f for f in ("living_area", "units", "year_built") if f not in values]
        for f in missing:
            values[f] = Value(getattr(believed, f), "estimate from typology", "estimated")
        hours = trace.seconds / 3600
        ask = missing and self.opts.request_docs and self.cfg["request_docs_if_decision_changes"]
        if ask and self._decision_depends(believed, missing):
            requests += 1
            trace.add("request_document", ",".join(missing))
            hours += float(self.cfg["doc_request_days"]) * 24
            if g.random() < 0.7 and all(f in truth_fields for f in missing):  # the landlord sends it (simulation)
                for f in missing:
                    values[f] = Value(truth_fields[f], "requested document", "requested")
                believed = self._believe(truth, values)
            else:
                flags.append("requested document did not arrive; estimate kept")
        if not self.opts.bill_calibration or "annual_kwh" not in values:
            believed.occupant_factor = 1.0
        else:
            ref = consumption(Building(**{**believed.__dict__, "occupant_factor": 1.0}))
            believed.occupant_factor = float(np.clip(float(values["annual_kwh"].value) / ref, 0.5, 1.6))

        cases, band = self._price(believed, trace)
        best = max(cases, key=lambda c: c.npv)
        if reviews:
            hours += reviews * settings().models["human_review_minutes"] / 60
        return Result(believed, values, best, cases, band, trace, reviews, requests, flags, hours)

    def _believe(self, truth: Building, values: dict[str, Value]) -> Building:
        v = {f: x.value for f, x in values.items()}
        units = round(float(v.get("units", 0))) or round(float(v.get("living_area", 700)) / 65)
        area = float(v.get("living_area", units * 65.0))
        year = int(v.get("year_built", DEFAULTS["year_built"]))
        ac = next(k for k, c in settings().buildings["age_classes"].items() if c["years"][0] <= min(max(year, 1919), 1994) <= c["years"][1])
        return Building(
            id=truth.id,
            region=truth.region,
            year_built=year,
            age_class=ac,
            units=max(units, 1),
            floors=int(np.clip(round(float(v.get("floors", DEFAULTS["floors"]))), 1, 12)),
            living_area=max(area, 100.0),
            heating=str(v.get("heating", DEFAULTS["heating"])),
            heating_age=int(v.get("heating_age", DEFAULTS["heating_age"])),
            rent_eur_m2=truth.rent_eur_m2,  # from the enquiry form
            done={
                "windows": bool(v.get("windows_done", False)),
                "roof": bool(v.get("roof_done", False)),
                "facade": bool(v.get("facade_done", False)),
                "basement": False,
            },
        )

    def _decision_depends(self, b: Building, missing: list[str]) -> bool:
        """Does the best package change if the estimated fields are 25% lower or higher?"""
        picks = set()
        for f in (0.75, 1.25):
            alt = Building(**{**b.__dict__})
            if "living_area" in missing:
                alt.living_area = b.living_area * f
            if "units" in missing:
                alt.units = max(round(b.units * f), 1)
            if "year_built" in missing:
                alt.year_built = int(np.clip(b.year_built + (-12 if f < 1 else 12), 1919, 1994))
                alt.age_class = next(
                    k for k, c in settings().buildings["age_classes"].items() if c["years"][0] <= alt.year_built <= c["years"][1]
                )
            cases = [evaluate(alt, p, self._costs(alt, p), rules(self.opts.rule_set)) for p in packages(alt)]
            picks.add(max(cases, key=lambda c: c.npv).package)
        return len(picks) > 1

    def _costs(self, b: Building, p: tuple[str, ...]) -> dict[str, float]:
        if self.opts.cost_model and self.costs is not None:
            return self.costs.p50(b, p)
        return {m: table_cost(b, m, q) for m, q in quantities(b, p).items()}

    def _price(self, b: Building, trace: Trace) -> tuple[list[Case], dict[str, tuple[float, float]]]:
        rs = rules(self.opts.rule_set)
        trace.add("rules", self.opts.rule_set)
        cases = [evaluate(b, p, self._costs(b, p), rs) for p in packages(b)]
        trace.add("price_packages", f"{len(cases)} packages")
        best = max(cases, key=lambda c: c.npv)
        band: dict[str, tuple[float, float]] = {}
        if self.opts.cost_model and self.costs is not None and best.package:
            pred = self.costs.predict(b, best.package)
            band = {m: (v[0.1], v[0.9]) for m, v in pred.items()}
        return cases, band
