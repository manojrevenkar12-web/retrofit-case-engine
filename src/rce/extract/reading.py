"""What a model returns for one document: each field as printed, with its unit, where it was found, and
how sure the model is. Interpretation (units, AN vs living area) happens in code afterwards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from rce.world.documents import Document


@dataclass
class Reading:
    field: str
    value: Any
    unit: str
    evidence: str | None  # page or region; None means the model did not cite one
    confidence: float
    doc: str


@dataclass
class Call:
    """One model call, for tracing: which model, what it cost and how long it took."""

    model: str
    tier: str
    eur: float
    seconds: float
    doc: str


class Reader(Protocol):
    def read(self, doc: Document, tier: str, ask: list[str], salt: str = "") -> tuple[list[Reading], Call]: ...
