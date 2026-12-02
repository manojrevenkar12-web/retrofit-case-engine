"""Contractor quotes checked against the bill of quantities from the documents and the cost model.

A quote is a list of line items. Typical problems: a quantity larger than the building has, the same
line twice, a unit price far above what similar projects paid, or an item left out (it comes back
later as a change order). The checker flags each line with the reason, so a person decides.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import settings
from rce.underwrite.costmodel import CostModel
from rce.world.building import Building, quantities

UNIT = {"facade": "m²", "roof": "m²", "basement": "m²", "windows": "m²", "heat_pump": "kW"}


@dataclass
class Line:
    id: str
    measure: str
    qty: float
    unit_price: float
    issue: str | None = None  # ground truth: the anomaly planted in this line, if any

    @property
    def total(self) -> float:
        return self.qty * self.unit_price


@dataclass
class Quote:
    building: str
    package: tuple[str, ...]
    lines: list[Line]
    missing: list[str] = field(default_factory=list)  # measures left out (ground truth)
    overbilled: float = 0.0  # euros above a fair quote (ground truth)


def make_quote(b: Building, package: tuple[str, ...], true_costs: dict[str, float], seed: int, n: int) -> Quote:
    cfg = settings().engine["quotes"]
    g = rng(seed, "quote", b.id, n)
    q = quantities(b, package)
    lines = [Line(f"{i + 1}", m, round(qty, 1), true_costs[m] / qty * float(g.normal(1.04, 0.05))) for i, (m, qty) in enumerate(q.items())]
    quote = Quote(b.id, package, lines)
    if g.random() < cfg["anomaly_share"] and lines:
        kinds = list(cfg["anomalies"])
        p = np.array([cfg["anomalies"][k] for k in kinds])
        kind = kinds[int(g.choice(len(kinds), p=p / p.sum()))]
        target = lines[int(g.integers(len(lines)))]
        if kind == "inflated_quantity":
            extra = target.qty * float(g.uniform(0.18, 0.45))
            quote.overbilled += extra * target.unit_price
            target.qty = round(target.qty + extra, 1)
            target.issue = kind
        elif kind == "price_outlier":
            new = target.unit_price * float(g.uniform(1.4, 1.9))
            quote.overbilled += (new - target.unit_price) * target.qty
            target.unit_price, target.issue = new, kind
        elif kind == "duplicate_line":
            dup = Line(f"{len(lines) + 1}", target.measure, target.qty, target.unit_price, kind)
            quote.overbilled += dup.total
            lines.append(dup)
        elif kind == "missing_item" and len(lines) > 1:
            lines.remove(target)
            quote.missing.append(target.measure)
            quote.overbilled += target.total * 0.25  # change orders cost more than the item priced up front
    return quote


@dataclass
class Finding:
    line: str
    measure: str
    reason: str
    euros: float


def check(quote: Quote, believed: Building, costs: CostModel) -> list[Finding]:
    cfg = settings().engine["quotes"]
    expected = quantities(believed, quote.package)
    bands = costs.predict(believed, quote.package)
    out: list[Finding] = []
    seen: dict[tuple[str, float], str] = {}
    for ln in quote.lines:
        key = (ln.measure, ln.qty)
        if key in seen:
            out.append(Finding(ln.id, ln.measure, f"same item and quantity as line {seen[key]}", ln.total))
            continue
        seen[key] = ln.id
        exp = expected.get(ln.measure)
        if exp and ln.qty > exp * (1 + cfg["quantity_tolerance"]):
            out.append(
                Finding(
                    ln.id,
                    ln.measure,
                    f"quantity {ln.qty:.0f} {UNIT[ln.measure]} vs {exp:.0f} from the documents",
                    (ln.qty - exp) * ln.unit_price,
                )
            )
            continue
        band = bands.get(ln.measure)
        if band and exp:
            hi = band[0.9] / exp * (1 + cfg["unit_price_tolerance"])
            if ln.unit_price > hi:
                out.append(
                    Finding(
                        ln.id,
                        ln.measure,
                        f"unit price €{ln.unit_price:,.0f} above €{hi:,.0f} (P90 of similar projects)",
                        (ln.unit_price - band[0.5] / exp) * ln.qty,
                    )
                )
    priced = {ln.measure for ln in quote.lines}
    for m in quote.package:
        if m not in priced:
            out.append(Finding("-", m, "in the agreed package but not priced", 0.0))
    return out


def llm_alone_check(quote: Quote, seed: int) -> list[Finding]:
    """A model shown the quote alone, with no bill of quantities or price history."""
    g = rng(seed, "llm_quote", quote.building)
    out = []
    for ln in quote.lines:
        p = 0.45 if ln.issue else 0.1
        if g.random() < p:
            out.append(Finding(ln.id, ln.measure, "looks high", 0.0))
    if quote.missing and g.random() < 0.3:
        out.append(Finding("-", quote.missing[0], "item may be missing", 0.0))
    return out


def score(quote: Quote, findings: list[Finding]) -> dict[str, Any]:
    flagged = {f.line for f in findings}
    bad = {ln.id for ln in quote.lines if ln.issue}
    missing_found = bool(quote.missing) and any(f.line == "-" and f.measure in quote.missing for f in findings)
    caught = bool(bad & flagged) or missing_found
    anomaly = bool(bad) or bool(quote.missing)
    return {
        "anomaly": anomaly,
        "caught": caught if anomaly else False,
        "false_flags": len(flagged - bad - {"-"}) + (1 if (any(f.line == "-" for f in findings) and not quote.missing) else 0),
        "lines": len(quote.lines),
        "overbilled": quote.overbilled,
        "prevented": quote.overbilled if caught else 0.0,
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    anomalies = [r for r in rows if r["anomaly"]]
    return {
        "quotes": len(rows),
        "with_problem": len(anomalies),
        "caught": sum(r["caught"] for r in anomalies),
        "false_flags": sum(r["false_flags"] for r in rows),
        "lines": sum(r["lines"] for r in rows),
        "overbilled": sum(r["overbilled"] for r in rows),
        "prevented": sum(r["prevented"] for r in rows),
    }


_ = field
