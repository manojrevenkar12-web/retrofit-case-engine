from functools import cache

import numpy as np

from rce.lab.run import run_portfolio


@cache
def result():
    return run_portfolio(11, limit=40)


def mean(design, key):
    return float(np.mean([x[key] for x in result()["rows"][design]]))


def test_engine_reads_better_than_one_model_call():
    assert mean("engine", "field_accuracy") > mean("llm_alone", "field_accuracy") + 0.15
    assert sum(x["hallucinated"] for x in result()["rows"]["engine"]) < sum(x["hallucinated"] for x in result()["rows"]["llm_alone"])


def test_engine_promises_what_it_delivers():
    err = {d: np.median([abs(x["npv_pred"] - x["npv"]) for x in result()["rows"][d]]) for d in ("status_quo", "llm_alone", "engine")}
    assert err["engine"] < err["status_quo"] and err["engine"] < err["llm_alone"]


def test_engine_decides_better_than_the_model_alone():
    assert mean("engine", "regret") < mean("llm_alone", "regret")


def test_quote_checker_catches_more_than_the_model_alone():
    q = result()["quotes"]
    assert q["engine"]["caught"] > q["llm_alone"]["caught"]
    assert q["no_check"]["caught"] == 0
