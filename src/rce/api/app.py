"""HTTP API: open a case from documents, check a contractor quote, answer a rule question.

`RCE_DEMO=1` (the container default) reads documents with the simulated model, so the service runs
without credentials; with ANTHROPIC_API_KEY set and RCE_DEMO=0, real PDFs and photos go to the
Messages API. Every case returns its trace: tools called, models used, cost and time.
"""

from __future__ import annotations

import base64
import os
import time
from collections import Counter
from functools import cache
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field

from rce.agent.case import CaseAgent, Options
from rce.core.settings import load_yaml, settings
from rce.extract.anthropic import AnthropicReader
from rce.extract.simulated import SimulatedModel
from rce.quotes.check import Line, Quote, check
from rce.rag.rulebook import Index, answer
from rce.underwrite.costmodel import CostModel
from rce.world.building import Building, build_portfolio
from rce.world.documents import Document, documents, truth_fields


class DocIn(BaseModel):
    kind: str = Field(pattern="^(energy_certificate|utility_bills|floor_plan|photos)$")
    media_type: str = "application/pdf"
    data_b64: str


class CaseIn(BaseModel):
    region: str = "berlin"
    rent_eur_m2: float = Field(gt=0, lt=40)
    documents: list[DocIn] = Field(min_length=1, max_length=12)


class LineIn(BaseModel):
    measure: str
    qty: float = Field(gt=0)
    unit_price: float = Field(gt=0)


class QuoteIn(BaseModel):
    case_id: str
    package: list[str]
    lines: list[LineIn]


@cache
def cost_model() -> CostModel:
    return CostModel(int(os.environ.get("RCE_COST_SEED", "1")))


def case_json(r: Any) -> dict[str, Any]:
    best = r.best
    return {
        "recommendation": {
            "package": list(best.package),
            "capex": round(best.capex),
            "subsidy": round(best.subsidy),
            "rent_increase_year": round(best.rent_increase_year),
            "value_uplift": round(best.value_uplift),
            "npv": round(best.npv),
            "class_after": best.class_after,
            "tenant_warm_rent_change_month": round(best.tenant_warm_rent_change_month),
        },
        "cost_band": {m: [round(lo), round(hi)] for m, (lo, hi) in r.cost_band.items()},
        "fields": {f: {"value": v.value, "source": v.source, "status": v.status} for f, v in r.values.items()},
        "alternatives": [{"package": list(c.package), "npv": round(c.npv)} for c in sorted(r.cases, key=lambda c: -c.npv)[:5]],
        "flags": r.flags,
        "reviews": r.reviews,
        "requests": r.requests,
        "trace": r.trace.as_list(),
        "model_eur": round(r.trace.eur, 4),
    }


def create_app() -> FastAPI:
    app = FastAPI(title="Retrofit case engine", version="0.1.0")
    demo = os.environ.get("RCE_DEMO", "1") == "1"
    index = Index()
    hits: Counter[tuple[str, int]] = Counter()
    stats: Counter[str] = Counter()
    cases: dict[str, Building] = {}

    @app.middleware("http")
    async def count(request: Request, call_next: Any) -> Response:
        t = time.time()
        resp: Response = await call_next(request)
        route = request.scope.get("route")
        hits[(getattr(route, "path", request.url.path), resp.status_code)] += 1
        stats["latency_ms_sum"] += int((time.time() - t) * 1000)
        return resp

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {"ok": True, "reader": "simulated" if demo else "anthropic"}

    @app.get("/metrics")
    def metrics() -> Response:
        lines = ["# TYPE rce_http_requests_total counter"]
        lines += [f'rce_http_requests_total{{path="{p}",status="{c}"}} {n}' for (p, c), n in sorted(hits.items())]
        for k in ("cases", "reviews", "requests", "refusals", "quote_findings"):
            lines.append(f"rce_{k}_total {stats[k]}")
        lines.append(f"rce_model_eur_total {stats['model_cents'] / 100:.2f}")
        lines.append(f"rce_http_latency_ms_sum {stats['latency_ms_sum']}")
        return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

    def run(b: Building, docs: list[Document], truth: dict[str, Any], reader: Any) -> dict[str, Any]:
        r = CaseAgent(reader, cost_model(), 0, Options()).run(b, docs, truth)
        stats["cases"] += 1
        stats["reviews"] += r.reviews
        stats["requests"] += r.requests
        stats["model_cents"] += int(r.trace.eur * 100)
        cases[b.id] = r.building
        return {"case_id": b.id} | case_json(r)

    @app.get("/v1/demo/cases/{seed}/{i}")
    def demo_case(seed: int, i: int) -> dict[str, Any]:
        """Run a simulated building from a portfolio, end to end."""
        if not 0 <= i < int(settings().buildings["buildings_per_seed"]):
            raise HTTPException(404, "no such building")
        b = build_portfolio(seed)[i]
        return run(b, documents(b, seed), truth_fields(b), SimulatedModel(seed))

    @app.post("/v1/cases")
    def open_case(body: CaseIn) -> dict[str, Any]:
        if demo:
            raise HTTPException(409, "the service runs in demo mode; set RCE_DEMO=0 and ANTHROPIC_API_KEY to read real documents")
        cid = f"C{int(time.time() * 1000) % 10**9}"
        docs = [
            Document(f"{cid}-{n}", d.kind, 1.0, meta={"bytes": base64.b64decode(d.data_b64), "media_type": d.media_type})
            for n, d in enumerate(body.documents)
        ]
        stub = Building(cid, body.region, 1965, "1958-1968", 1, 1, 100.0, "gas", 15, body.rent_eur_m2)
        # without a ground truth, a review means a person enters the value; here it stays unknown
        return run(stub, docs, {}, AnthropicReader())

    @app.post("/v1/quotes/check")
    def quote_check(body: QuoteIn) -> dict[str, Any]:
        b = cases.get(body.case_id)
        if b is None:
            raise HTTPException(404, "open the case first; the quote is checked against its documents")
        q = Quote(b.id, tuple(body.package), [Line(str(n + 1), ln.measure, ln.qty, ln.unit_price) for n, ln in enumerate(body.lines)])
        found = check(q, b, cost_model())
        stats["quote_findings"] += len(found)
        return {"findings": [f.__dict__ for f in found]}

    @app.get("/v1/rules/answer")
    def rules_answer(q: str) -> dict[str, Any]:
        cfg = load_yaml("rag_questions.yaml")
        a = answer(index, q[:500], float(cfg["threshold"]), float(cfg["min_coverage"]))
        if a["cited"] is None:
            stats["refusals"] += 1
        return a

    return app
