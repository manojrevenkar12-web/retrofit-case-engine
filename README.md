# Retrofit case engine

Multimodal underwriting for energy retrofits of multi-family buildings. A landlord sends what they have: an energy
certificate, utility bills, a floor plan, phone photos. The engine reads them with a multimodal model, cites the
page or photo region behind every value, catches the usual traps (usable area vs living area, cubic metres vs kWh,
outdated certificates), and prices every package of measures under the rules in force since the July 2026 reform:
BEG EM subsidies, the §559/§559e modernisation rent increase, the CO2 cost split. When the contractor quotes come
in, it checks them against the quantities in the documents and the prices of past projects.

Built for a renovation platform whose promise is a predictable investment case "in a few clicks", where today an
energy consultant visits, a spreadsheet prices measures per m², and the case is off by tens of thousands of euros.

![Dashboard](docs/dashboard.png)

## Results

Everything below comes from simulated portfolios with their own truth. It is not measured at a real company; the
[limits](#limits) say what that means.

<!-- results:start -->
Held-out seeds 41, 42, 43, run once (config `0b7795930c8452cf`): 3 simulated portfolios, 360 multi-family buildings with the documents their landlords would send. Every design sees the same documents and is scored against the same truth: what each package really costs, what it really saves, and the rules in force in December 2026. The cost model learned from 781 completed projects per portfolio.

**From documents to a recommendation**

| How the case is made | Fields right | Values invented | Regret per building | Wrong call (> €25k regret) | Capex error (median) | Promised vs real NPV (median gap) | Time to first estimate (median / p90) | Model cost per case |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| Energy consultant visit + €/m² spreadsheet | 100% | 0 | €10,280 | 11% | 39% | €57,285 | 14 days / 14 days | - |
| One multimodal model call reads everything and recommends | 62% | 155 | €29,675 | 37% | 25% | €56,868 | 1 min / 1 min | €0.120 |
| **This engine** | 93% | 2 | €8,074 | 8% | 13% | €12,973 | 1 min / 3 days | €0.065 |
| Engine without cross-checks between documents | 92% | 2 | €8,444 | 9% | 13% | €12,973 | 1 min / 3 days | €0.056 |
| Engine without the evidence rule (values need a page or region) | 91% | 80 | €13,368 | 16% | 13% | €16,570 | 2 h / 3 h | €0.407 |
| Engine pricing from the planning table instead of past projects | 93% | 2 | €8,105 | 8% | 17% | €20,387 | 1 min / 3 days | €0.065 |
| Engine without calibrating to the utility bills | 93% | 2 | €8,082 | 8% | 13% | €12,976 | 1 min / 3 days | €0.065 |
| Engine on the fast model only (no strong re-read) | 91% | 10 | €9,941 | 11% | 13% | €14,192 | 30 min / 3 days | €0.013 |
| Engine with rules as a model remembers them (before the July 2026 reform) | 93% | 2 | €8,721 | 10% | 12% | €14,245 | 1 min / 3 days | €0.065 |

Regret is what the landlord loses against the best package for that building, in today's money over 15 years: subsidy, the modernisation rent increase tenants will actually pay, the landlord's CO2 share, and the value of a better energy class. Against one model call, the engine's regret is lower by €21,601 per building (95% bootstrap interval €17,696 to €25,891). Against the consultant the difference is €2,206 (interval €-882 to €5,256), so its calls are statistically indistinguishable from a site visit's, made in 1 min instead of 14 days, for €0.06 of model calls instead of a €1,800 fee.

Where it differs most is the promise. The consultant's €/m² spreadsheet and calculated demand put the investment case €57,285 away from what the building delivers (median); the engine €12,973 (the gap shrinks by €37,769 to €47,137 per building, 95% interval). It still promises €12,383 more than it delivers on average: picking the best of several estimates favours the ones that came out too high.

The engine's P10-P90 cost band held the real cost in 71% of cases (80% would be calibrated). Reviews by a person: 14 across 360 buildings; requests for a missing document: 49, made only when the recommendation would change with the missing value.

**Contractor quotes** (one per recommended package; a third carry a planted problem: inflated quantity, duplicate line, price far above similar projects, or an item left out)

| Check | Problems caught | Lines flagged wrongly | Overbilling stopped |
|---|--:|--:|--:|
| No check | 0 of 96 | 0 of 941 | €0 of €5,143,872 |
| Model reads the quote alone | 43 of 96 | 87 of 941 | €2,395,864 of €5,143,872 |
| **Engine**: quantities from the documents, prices from past projects | 89 of 96 | 43 of 941 | €4,771,868 of €5,143,872 |

**Rule questions** (GModG, BEG EM, §559/§559e BGB, CO2 cost split; English and German)

| Answered from | Questions | Right | Wrong | Said it cannot answer (rightly / wrongly) |
|---|--:|--:|--:|--:|
| Model memory (tuning set) | 38 | 14 | 21 | 3 / 0 |
| **Rule book with citations** (tuning set) | 38 | 28 | 1 | 8 / 1 |
| Rule book, always answering (tuning set) | 38 | 29 | 9 | 0 / 0 |
| Model memory (held-out set) | 12 | 7 | 5 | 0 / 0 |
| **Rule book with citations** (held-out set) | 12 | 8 | 1 | 2 / 1 |
| Rule book, always answering (held-out set) | 12 | 9 | 3 | 0 / 0 |

A model answering from memory gets the 2026 changes wrong: the 65% heating rule is gone, eligible costs now fall with the number of flats, and the heat pump efficiency bonus was removed. Used inside the engine, remembered rules change the regret per building from €8,074 to €8,721, the promise gap from €12,973 to €14,245, and the subsidy error from €5,077 to €6,715: the reform matters more to what is promised than to which package wins.

The model alone invented 155 values for fields no document showed and read 38% of fields wrong. The traps are in the documents: certificates state usable area (AN), not living area; floor plans may show gross area; gas bills come in cubic metres. The engine converts units in code and cross-checks every field it can read twice.
<!-- results:end -->

## How it works

```
documents ──▶ read each one (fast multimodal model, forced tool call: value, unit as printed, page/region, confidence)
                 │  no page or region → no value
                 ▼
          normalise in code (AN → living area, BGF → living area, m³ gas → kWh, "1.250,5" → 1250.5)
                 ▼
          cross-check fields read twice ──disagree──▶ strong model re-reads ──still disagree──▶ person reviews
                 ▼
          missing value? estimate it; ask the landlord only if the best package changes with it
                 ▼
          building model: heat losses, prebound effect, calibrated to the bills
                 ▼
          every package: cost (quantile model from past projects, P10-P50-P90), subsidy, collectible rent increase,
          CO2 share, energy class and value ── best by net present value, with the alternatives
                 ▼
          contractor quote ──▶ quantities vs documents, unit prices vs P90 of similar projects, duplicates, missing items
```

- **The model reads; code decides.** Units, conversions, cross-checks, pricing and rules are code. Every value in a
  case says where it came from: `B41-007-cert: p1 Gebäudenutzfläche (AN)`, `review`, or `estimate from typology`.
- **Strong model only where it pays.** The fast model reads everything; the strong one re-reads only documents with
  a low-confidence or conflicting field. The trace records each call's model, cost and time.
- **Rules from a cited rule book, not model memory** ([config/rulebook/rules.md](config/rulebook/rules.md)). The
  rule service answers only from a passage and cites it, or says it cannot answer.
- **Decision-aware document requests.** A missing value is estimated; the landlord is asked for the document only
  when the recommendation would change across the plausible range.

## What is in the repository

| Part | Where |
|---|---|
| Buildings, documents with their traps, past projects, contractor quotes | `src/rce/world/`, `src/rce/quotes/` |
| Case agent: tools, escalation, review, requests, trace | `src/rce/agent/case.py`, `src/rce/obs/trace.py` |
| Anthropic Messages API reader: PDFs as document blocks, photos as image blocks, forced tool call, retries | `src/rce/extract/anthropic.py` (tested with `httpx.MockTransport`) |
| Heat model, finance and rules, quantile cost model (scikit-learn) | `src/rce/world/building.py`, `src/rce/underwrite/` |
| Rule book retrieval (BM25 with a German glossary, coverage gate, citations) | `src/rce/rag/rulebook.py` |
| API: demo case, live case from files, quote check, rule answers, `/metrics` | `src/rce/api/app.py` |
| Dashboard (React, TypeScript, Framer Motion) | `ui/` |
| Docker image, Terraform for AWS (ECR, ECS Fargate, S3 with KMS for documents, Secrets Manager, CloudWatch) | `Dockerfile`, `deploy/terraform/` |
| CI: ruff, mypy, pytest on 3.12 and 3.13, held-out lock, Terraform validate, UI tests and build, Docker smoke test | `.github/workflows/ci.yml` |

## Limits

- **Simulated.** Buildings, documents, model error rates, costs and quotes are generated from settings in
  `config/`. The results compare designs under the same conditions; they are not what a real portfolio would show.
- **The heat model is simple** (transmission, ventilation, gains, hot water, system efficiency, a prebound factor),
  not a DIN V 18599 calculation. It is the same for every design.
- **Value uplift per energy class and the warm-rent tolerance are assumptions** (`config/costs.yaml`), and they
  drive much of the net present value. Change them and rerun `rce dev`.
- **Rules are my paraphrase** of the sources linked in the rule book, as of December 2026. The heat pump efficiency
  condition for rent increases is taken from reporting on the GModG and should be checked against the final text.
- **The experiments use a simulated model.** The real reader is tested against a mocked API, not run live here.
- **The rule questions are few** (38 for tuning, 12 held out) and the retrieval is lexical.

## Run it

```bash
pip install -e ".[dev]"
pytest -q
rce case --seed 1 --building 3      # one building end to end, with evidence and trace
rce serve                           # API on :8890 (demo mode: simulated reader)
cd ui && npm ci && npm run dev      # dashboard
```

Held-out seeds ran once and are sealed in `results/heldout.lock.json`; CI fails if the results or `config/` change.
