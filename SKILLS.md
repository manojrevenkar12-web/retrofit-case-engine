# SKILLS.md

Repeatable tasks for people and coding agents.

## Update the rules after a change in law or subsidy

1. Edit the passage in `config/rulebook/rules.md` (keep the source line) and the numbers in `config/rules.yaml`.
2. Add a question for the change to `config/rag_questions.yaml` (tuning set) and run `pytest tests/test_rag.py`.
3. Run `rce dev`. The held-out run stays sealed; the lock check fails in CI until a new held-out run is made on purpose.

## Add a document type (for example a heating maintenance report)

1. Generate it from the truth in `src/rce/world/documents.py`, with the traps it really has.
2. Add any new unit to `normalise` in `src/rce/agent/case.py` and a test in `tests/test_agent.py`.
3. Add the field to the reader's schema (`FIELDS`); the Anthropic reader picks it up from there.

## Add a measure (for example PV or ventilation with heat recovery)

1. Add it to `config/costs.yaml` and `MEASURES` in `src/rce/world/building.py`, with its effect in the heat model.
2. Add its subsidy and rent rules in `src/rce/underwrite/finance.py` and `config/rules.yaml`.
3. The cost model and quote checker learn it from past projects with no other change.

## Run a real document

Set `RCE_DEMO=0` and `ANTHROPIC_API_KEY`, start `rce serve`, and POST base64 files to `/v1/cases`. Fields that still
disagree come back as `needs_review`.

## Refresh the README and dashboard

`rce report && rce snapshot`, then `cd ui && npm run build` and retake the screenshots in `docs/`.
