"""A simulated multimodal model that reads documents the way a hosted model does: mostly right,
sometimes a misread digit or a wrong value, and, when asked for something the page does not show,
sometimes a plausible invention. Rates are in config/models.yaml."""

from __future__ import annotations

from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import settings
from rce.extract.reading import Call, Reading
from rce.world.documents import Document

PLAUSIBLE: dict[str, Any] = {
    "year_built": lambda g: int(g.integers(1950, 1980)),
    "units": lambda g: int(g.integers(6, 16)),
    "floors": lambda g: int(g.integers(3, 6)),
    "living_area": lambda g: float(g.integers(500, 1100)),
    "heating": lambda g: "gas",
    "heating_age": lambda g: int(g.integers(8, 25)),
    "final_kwh_m2": lambda g: float(g.integers(120, 190)),
    "annual_kwh": lambda g: float(g.integers(60000, 140000)),
    "windows_done": lambda g: bool(g.random() < 0.5),
    "roof_done": lambda g: False,
    "facade_done": lambda g: False,
}
CATEGORIES = {"heating": ["gas", "oil", "district"]}


def _misread_digit(v: float, g: np.random.Generator) -> float:
    s = str(round(v))
    i = int(g.integers(len(s)))
    d = str((int(s[i]) + int(g.integers(1, 9))) % 10)
    out = s[:i] + d + s[i + 1 :]
    return float(out.lstrip("0") or "0")


class SimulatedModel:
    def __init__(self, seed: int, evidence_rule: bool = True) -> None:
        self.seed, self.evidence_rule = seed, evidence_rule
        self.m = settings().models

    def read(self, doc: Document, tier: str, ask: list[str], salt: str = "") -> tuple[list[Reading], Call]:
        t = self.m["tiers"][tier]
        g = rng(self.seed, "read", doc.id, tier, salt)
        out = []
        for f in ask:
            shown = doc.shows.get(f)
            if shown is None:
                p = self.m["hallucinate_missing_with_evidence_rule"] if self.evidence_rule else self.m["hallucinate_missing"]
                if g.random() < p:
                    out.append(Reading(f, PLAUSIBLE[f](g), "", "p1" if self.evidence_rule else None, 0.6, doc.id))
                continue
            v, wrong = shown.value, False
            if isinstance(v, bool):
                if g.random() < t["field_error"]:
                    v, wrong = not v, True
            elif isinstance(v, str):
                if g.random() < t["field_error"]:
                    opts = [c for c in CATEGORIES.get(f, [v]) if c != v] or [v]
                    v, wrong = opts[int(g.integers(len(opts)))], True
            else:
                if g.random() < t["ocr_digit_error"] * (1.6 - doc.quality):
                    v, wrong = _misread_digit(float(v), g), True
                elif g.random() < t["field_error"]:
                    v, wrong = float(v) * float(g.uniform(0.7, 1.3)), True
            conf = 0.92 if not wrong else (0.5 if g.random() < 0.5 else 0.9)
            out.append(Reading(f, v, shown.unit, shown.where, conf, doc.id))
        return out, Call(t["model"], tier, float(t["eur_per_doc"]), float(t["seconds_per_doc"]), doc.id)
