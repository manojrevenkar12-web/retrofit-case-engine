"""Run every design on a set of seeds and summarise. Dev seeds are for tuning; held-out seeds run once."""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from typing import Any

import numpy as np

from rce.core.rng import rng
from rce.core.settings import ROOT, config_hash, settings
from rce.lab.run import DESIGNS, run_portfolio
from rce.rag.rulebook import evaluate as rag_eval
from rce.world.building import CLASSES


def run_seed(seed: int, split: str) -> dict[str, Any]:
    t = time.time()
    out = run_portfolio(seed)
    out["rag"] = {"questions": rag_eval(seed, "questions")}
    if split == "heldout":
        out["rag"]["heldout_questions"] = rag_eval(seed, "heldout_questions")
    out["seconds"] = time.time() - t
    return out


def _ci(x: np.ndarray, seed: int = 7, n: int = 2000) -> list[float]:
    g = rng(seed, "boot")
    means = [float(np.mean(x[g.integers(0, len(x), len(x))])) for _ in range(n)]
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def summarise(runs: list[dict[str, Any]], split: str, seeds: list[int]) -> dict[str, Any]:
    designs = []
    for d in DESIGNS:
        rows = [x for r in runs for x in r["rows"][d]]
        reg = np.array([x["regret"] for x in rows])
        ape = np.array([abs(x["capex_pred"] - x["capex_true"]) / x["capex_true"] for x in rows if x["capex_true"] > 0])
        err = np.array([x["npv_pred"] - x["npv"] for x in rows])
        band = [x["in_band"] for x in rows if x["in_band"] is not None]
        hours = np.array([x["hours"] for x in rows])
        designs.append(
            {
                "design": d,
                "buildings": len(rows),
                "regret_mean": float(reg.mean()),
                "wrong_share": float(np.mean(reg > 25000)),
                "capex_ape_median": float(np.median(ape)) if len(ape) else 0.0,
                "npv_error_median": float(np.median(np.abs(err))),
                "overpromise_mean": float(err.mean()),
                "warm_rent_err_median": float(np.median([x["warm_rent_err"] for x in rows])),
                "subsidy_err_median": float(np.median([abs(x["subsidy_pred"] - x["subsidy_true"]) for x in rows])),
                "field_accuracy": float(np.mean([x["field_accuracy"] for x in rows])),
                "hallucinated": int(sum(x["hallucinated"] for x in rows)),
                "reviews": int(sum(x["reviews"] for x in rows)),
                "requests": int(sum(x["requests"] for x in rows)),
                "model_eur_per_case": float(np.mean([x["model_eur"] for x in rows])),
                "other_eur_per_case": float(np.mean([x["other_eur"] for x in rows])),
                "hours_median": float(np.median(hours)),
                "hours_p90": float(np.percentile(hours, 90)),
                "band_coverage": float(np.mean(band)) if band else None,
            }
        )
    by = {d: [x for r in runs for x in r["rows"][d]] for d in DESIGNS}
    eng = np.array([x["regret"] for x in by["engine"]])
    paired = {
        o: {"mean": float(np.mean(np.array([x["regret"] for x in by[o]]) - eng)), "ci95": _ci(np.array([x["regret"] for x in by[o]]) - eng)}
        for o in ("status_quo", "llm_alone")
    }
    err_e = np.abs([x["npv_pred"] - x["npv"] for x in by["engine"]])
    err_sq = np.abs([x["npv_pred"] - x["npv"] for x in by["status_quo"]])
    names = [c for c, _ in CLASSES]
    before = Counter(x["class_before"] for x in by["engine"])
    after = Counter(x["class_after_true"] for x in by["engine"])
    quotes: dict[str, dict[str, float]] = {}
    for r in runs:
        for k, v in r["quotes"].items():
            q = quotes.setdefault(k, {})
            for kk, vv in v.items():
                q[kk] = q.get(kk, 0) + vv
    rag: dict[str, dict[str, dict[str, int]]] = {}
    for r in runs[:1]:  # the questions are the same for every seed; the model-memory draw uses the first seed
        rag = r["rag"]
    packages = Counter("+".join(x["package"]) or "nothing" for x in by["engine"])
    return {
        "split": split,
        "seeds": seeds,
        "config_hash": config_hash(),
        "generated": time.strftime("%Y-%m-%d"),
        "portfolios": len(runs),
        "buildings": sum(r["buildings"] for r in runs),
        "history_projects": runs[0]["history_projects"],
        "designs": designs,
        "paired_regret_vs_engine": paired,
        "npv_error_diff_ci95": _ci(err_sq - err_e),
        "classes": {"names": names, "before": [before.get(c, 0) for c in names], "after": [after.get(c, 0) for c in names]},
        "packages": packages.most_common(8),
        "quotes": quotes,
        "rag": rag,
        "stories": [r["story"] | {"seed": r["seed"]} for r in runs if r["story"]],
    }


def run_split(split: str) -> dict[str, Any]:
    seeds = [int(x) for x in settings().engine["seeds"][split]]
    parts = ROOT / "results" / "parts" / split
    parts.mkdir(parents=True, exist_ok=True)
    runs = []
    for seed in seeds:
        f = parts / f"{seed}.json"
        if not f.exists():
            r = run_seed(seed, split)
            f.write_text(json.dumps(r, default=float))
            print(f"seed {seed}: {r['seconds']:.0f}s", file=sys.stderr, flush=True)
        runs.append(json.loads(f.read_text()))
    out = summarise(runs, split, seeds)
    (ROOT / "results" / f"{split}.json").write_text(json.dumps(out, indent=1, default=float))
    return out
