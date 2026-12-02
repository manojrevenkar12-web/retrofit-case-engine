# AGENTS.md

Multimodal underwriting for energy retrofits of multi-family buildings: read a landlord's documents, price every
package of measures under the current rules, check contractor quotes. A simulated portfolio with its own truth scores
every design.

## Invariants

1. **The model reads; code decides.** A model returns values as printed, with unit, location and confidence. Units,
   conversions, cross-checks, pricing, rules and the recommendation are code.
2. **No location, no value.** A reading without a page or region is dropped. Every value in a case has a source:
   a document region, `review`, `requested document` or `estimate from typology`.
3. **Escalate by cause.** The strong model re-reads only documents with a low-confidence or conflicting field; a
   person reviews only what still disagrees.
4. **Ask the landlord only when it matters.** A missing value is estimated; a document is requested only if the best
   package changes across the plausible range.
5. **Rules come from the rule book** (`config/rulebook/rules.md`, each passage with its source), never from model memory.
   The rule service cites a passage or says it cannot answer.
6. **The truth is never shown to a design.** `true_costs`, `truth_fields` and real consumption are used only to score.
7. **Held-out seeds run once.** `results/heldout.lock.json` seals results and config; CI checks it.
8. **README numbers are generated** by `rce report`. Never edit them by hand.
9. **Every setting lives in `config/`** and is read through `rce.core.settings`.

## Layout

| Folder | What |
|---|---|
| `config/` | buildings, costs and energy prices, rules (2026), model tiers and error rates, engine settings, rule book, rule questions |
| `src/rce/world/` | buildings and the heat model, documents with their traps |
| `src/rce/extract/` | reading interface, simulated model, Anthropic Messages API reader |
| `src/rce/agent/case.py` | the case agent: tools, normalisation, cross-checks, escalation, review, requests |
| `src/rce/underwrite/` | finance and rules, quantile cost model |
| `src/rce/quotes/` | contractor quote generation and checking |
| `src/rce/rag/` | rule book retrieval and evaluation |
| `src/rce/obs/` | trace spans per tool and model call |
| `src/rce/lab/` | experiments, scoring, report, dashboard snapshot |
| `src/rce/api/` | FastAPI service |
| `ui/` | dashboard (React, TypeScript, Framer Motion), reads `ui/public/snapshot.json` |
| `deploy/terraform/` | AWS: S3 with KMS, ECR, ECS Fargate, Secrets Manager, CloudWatch |

## Commands

```bash
pip install -e ".[dev]"
ruff check src tests scripts && ruff format --check src tests scripts && mypy && pytest -q
rce dev                  # dev seeds
rce heldout              # held-out seeds, once; then python scripts/lock.py
rce report && rce snapshot
rce case --seed 1 --building 3
rce serve
cd ui && npm ci && npm test && npm run build
```

## Conventions

- Python 3.12, ruff (line length 140), mypy with `check_untyped_defs`, pytest. TypeScript strict in `ui/`.
- Money in euros, energy in kWh, areas in m² of living area unless a field says AN or BGF.
- Commits are authored by Manoj Kumar Prakash.
