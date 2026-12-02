"""Spans for every tool call and model call in a case: what ran, on which model, cost and time.
The API exports them as Prometheus counters; experiments sum them per case."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Span:
    tool: str
    detail: str = ""
    model: str = ""
    eur: float = 0.0
    seconds: float = 0.0


@dataclass
class Trace:
    spans: list[Span] = field(default_factory=list)

    def add(self, tool: str, detail: str = "", model: str = "", eur: float = 0.0, seconds: float = 0.0) -> None:
        self.spans.append(Span(tool, detail, model, eur, seconds))

    @property
    def eur(self) -> float:
        return sum(s.eur for s in self.spans)

    @property
    def seconds(self) -> float:
        return sum(s.seconds for s in self.spans)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for s in self.spans:
            out[s.tool] = out.get(s.tool, 0) + 1
        return out

    def as_list(self) -> list[dict[str, Any]]:
        return [s.__dict__ for s in self.spans]
