"""Writes the held-out results into the README. Numbers are never typed by hand."""

from __future__ import annotations

from typing import Any

from rce.core.settings import ROOT

LABEL = {
    "status_quo": "Energy consultant visit + €/m² spreadsheet",
    "llm_alone": "One multimodal model call reads everything and recommends",
    "engine": "**This engine**",
    "no_cross_checks": "Engine without cross-checks between documents",
    "no_evidence_rule": "Engine without the evidence rule (values need a page or region)",
    "no_cost_model": "Engine pricing from the planning table instead of past projects",
    "no_bill_calibration": "Engine without calibrating to the utility bills",
    "fast_model_only": "Engine on the fast model only (no strong re-read)",
    "rules_from_model_memory": "Engine with rules as a model remembers them (before the July 2026 reform)",
}


def eur(x: float) -> str:
    return f"€{x:,.0f}"


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def hours(h: float) -> str:
    if h < 1:
        return f"{max(h * 60, 1):.0f} min"
    return f"{h:.0f} h" if h < 48 else f"{h / 24:.0f} days"


def _verdict(lo: float, hi: float) -> str:
    """Positive differences mean the other design loses more than the engine."""
    if lo > 0:
        return "better than"
    if hi < 0:
        return "worse than"
    return "statistically indistinguishable from"


def render(r: dict[str, Any]) -> str:
    d = {x["design"]: x for x in r["designs"]}
    e, sq, la = d["engine"], d["status_quo"], d["llm_alone"]
    pr = r["paired_regret_vs_engine"]
    q = r["quotes"]
    out = [
        f"Held-out seeds {', '.join(map(str, r['seeds']))}, run once (config `{r['config_hash']}`): {r['portfolios']} simulated "
        f"portfolios, {r['buildings']} multi-family buildings with the documents their landlords would send. Every design sees the same "
        "documents and is scored against the same truth: what each package really costs, what it really saves, and the rules in force "
        f"in December 2026. The cost model learned from {r['history_projects']:,} completed projects per portfolio.",
        "",
        "**From documents to a recommendation**",
        "",
        "| How the case is made | Fields right | Values invented | Regret per building | Wrong call (> €25k regret) | Capex error (median) | Promised vs real NPV (median gap) | Time to first estimate (median / p90) | Model cost per case |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for k, label in LABEL.items():
        x = d[k]
        out.append(
            f"| {label} | {pct(x['field_accuracy'])} | {x['hallucinated']} | {eur(x['regret_mean'])} | {pct(x['wrong_share'])} "
            f"| {pct(x['capex_ape_median'])} | {eur(x['npv_error_median'])} | {hours(x['hours_median'])} / {hours(x['hours_p90'])} "
            f"| {'€' + format(x['model_eur_per_case'], '.3f') if x['model_eur_per_case'] else '-'} |"
        )
    lo, hi = pr["llm_alone"]["ci95"]
    slo, shi = pr["status_quo"]["ci95"]
    nlo, nhi = r["npv_error_diff_ci95"]
    out += [
        "",
        "Regret is what the landlord loses against the best package for that building, in today's money over 15 years: subsidy, the "
        "modernisation rent increase tenants will actually pay, the landlord's CO2 share, and the value of a better energy class. "
        f"Against one model call, the engine's regret is lower by {eur(pr['llm_alone']['mean'])} per building (95% bootstrap interval "
        f"{eur(lo)} to {eur(hi)}). Against the consultant the difference is {eur(pr['status_quo']['mean'])} (interval {eur(slo)} to {eur(shi)}), "
        f"so its calls are {_verdict(slo, shi)} a site visit's, made in {hours(e['hours_median'])} instead of {hours(sq['hours_median'])}, for "
        f"€{e['model_eur_per_case']:.2f} of model calls instead of a {eur(sq['other_eur_per_case'])} fee.",
        "",
        f"Where it differs most is the promise. The consultant's €/m² spreadsheet and calculated demand put the investment case "
        f"{eur(sq['npv_error_median'])} away from what the building delivers (median); the engine {eur(e['npv_error_median'])} "
        f"(the gap shrinks by {eur(nlo)} to {eur(nhi)} per building, 95% interval). It still promises {eur(e['overpromise_mean'])} more "
        "than it delivers on average: picking the best of several estimates favours the ones that came out too high.",
        "",
        f"The engine's P10-P90 cost band held the real cost in {pct(e['band_coverage'] or 0)} of cases (80% would be calibrated). "
        f"Reviews by a person: {e['reviews']} across {e['buildings']} buildings; requests for a missing document: {e['requests']}, made only "
        "when the recommendation would change with the missing value.",
        "",
        "**Contractor quotes** (one per recommended package; a third carry a planted problem: inflated quantity, duplicate line, "
        "price far above similar projects, or an item left out)",
        "",
        "| Check | Problems caught | Lines flagged wrongly | Overbilling stopped |",
        "|---|--:|--:|--:|",
    ]
    for k, label in (
        ("no_check", "No check"),
        ("llm_alone", "Model reads the quote alone"),
        ("engine", "**Engine**: quantities from the documents, prices from past projects"),
    ):
        x = q[k]
        out.append(
            f"| {label} | {int(x['caught'])} of {int(x['with_problem'])} | {int(x['false_flags'])} of {int(x['lines'])} | {eur(x['prevented'])} of {eur(x['overbilled'])} |"
        )
    rag = r["rag"]
    out += [
        "",
        "**Rule questions** (GModG, BEG EM, §559/§559e BGB, CO2 cost split; English and German)",
        "",
        "| Answered from | Questions | Right | Wrong | Said it cannot answer (rightly / wrongly) |",
        "|---|--:|--:|--:|--:|",
    ]
    names = {
        "model_memory": "Model memory",
        "rule_book": "**Rule book with citations**",
        "rule_book_no_threshold": "Rule book, always answering",
    }
    for split, title in (("questions", "tuning set"), ("heldout_questions", "held-out set")):
        if split not in rag:
            continue
        for k, label in names.items():
            x = rag[split][k]
            n = sum(x.values())
            out.append(f"| {label} ({title}) | {n} | {x['right']} | {x['wrong']} | {x['refused_right']} / {x['refused_wrong']} |")
    out += [
        "",
        f"A model answering from memory gets the 2026 changes wrong: the 65% heating rule is gone, eligible costs now fall with the number of "
        f"flats, and the heat pump efficiency bonus was removed. Used inside the engine, remembered rules change the regret per building from "
        f"{eur(e['regret_mean'])} to {eur(d['rules_from_model_memory']['regret_mean'])}, the promise gap from {eur(e['npv_error_median'])} to "
        f"{eur(d['rules_from_model_memory']['npv_error_median'])}, and the subsidy error from {eur(e['subsidy_err_median'])} to "
        f"{eur(d['rules_from_model_memory']['subsidy_err_median'])}: the reform matters more to what is promised than to which package wins.",
        "",
        f"The model alone invented {la['hallucinated']} values for fields no document showed and read {pct(1 - la['field_accuracy'])} of fields "
        "wrong. The traps are in the documents: certificates state usable area (AN), not living area; floor plans may show gross area; gas bills "
        "come in cubic metres. The engine converts units in code and cross-checks every field it can read twice.",
    ]
    return "\n".join(out)


def write_readme(r: dict[str, Any]) -> None:
    p = ROOT / "README.md"
    text = p.read_text()
    a, b = "<!-- results:start -->", "<!-- results:end -->"
    i, j = text.index(a), text.index(b)
    p.write_text(text[: i + len(a)] + "\n" + render(r) + "\n" + text[j:])
