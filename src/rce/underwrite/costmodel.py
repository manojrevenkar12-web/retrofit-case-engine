"""Cost model learned from completed projects: how far each building's real costs sit from the planning
table, with a P10-P90 band. Gradient-boosted quantile regression on building features."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor

from rce.core.rng import rng
from rce.core.settings import settings
from rce.world.building import MEASURES, Building, build_portfolio, quantities, table_cost, true_costs

AGE = ["1919-1948", "1949-1957", "1958-1968", "1969-1978", "1979-1994"]


def features(b: Building, measure: str, qty: float) -> list[float]:
    regions = list(settings().buildings["regions"])
    return [
        float(b.floors),
        float(b.units),
        float(AGE.index(b.age_class)),
        float(np.log(max(qty, 1.0))),
        *[1.0 if b.region == r else 0.0 for r in regions],
        *[1.0 if measure == m else 0.0 for m in MEASURES],
    ]


@dataclass
class History:
    x: np.ndarray
    y: np.ndarray  # log(true cost / table cost)


def history(seed: int) -> History:
    """Completed projects from earlier work: other buildings, other measures, their real final costs."""
    n = int(settings().engine["costmodel"]["history_projects"])
    xs, ys = [], []
    hist_seed = 10_000 + seed
    buildings: list[Building] = []
    while len(buildings) < n // 3:
        buildings += build_portfolio(hist_seed + len(buildings))
    g = rng(seed, "history")
    for b in buildings[: n // 3]:
        open_ = [m for m in MEASURES if not b.done.get(m) and not (m == "heat_pump" and b.heating == "district")]
        k = int(g.integers(1, len(open_) + 1)) if open_ else 0
        pkg = tuple(sorted(g.choice(open_, size=k, replace=False).tolist())) if k else ()
        real = true_costs(b, pkg, hist_seed)
        for m, q in quantities(b, pkg).items():
            xs.append(features(b, m, q))
            ys.append(np.log(real[m] / table_cost(b, m, q)))
    return History(np.array(xs), np.array(ys))


class CostModel:
    def __init__(self, seed: int) -> None:
        h = history(seed)
        self.models = {}
        for qn in settings().engine["costmodel"]["quantiles"]:
            m = GradientBoostingRegressor(loss="quantile", alpha=qn, n_estimators=150, max_depth=3, learning_rate=0.05, random_state=seed)
            m.fit(h.x, h.y)
            self.models[qn] = m
        self.n = len(h.y)

    def predict(self, b: Building, package: tuple[str, ...]) -> dict[str, dict[float, float]]:
        """Per measure: cost at each quantile."""
        out = {}
        for m, q in quantities(b, package).items():
            x = np.array([features(b, m, q)])
            base = table_cost(b, m, q)
            out[m] = {qn: base * float(np.exp(model.predict(x)[0])) for qn, model in self.models.items()}
        return out

    def p50(self, b: Building, package: tuple[str, ...]) -> dict[str, float]:
        return {m: v[0.5] for m, v in self.predict(b, package).items()}
