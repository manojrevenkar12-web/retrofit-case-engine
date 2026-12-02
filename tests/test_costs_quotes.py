from functools import cache

import numpy as np

from rce.quotes.check import Line, Quote, check, make_quote, score
from rce.underwrite.costmodel import CostModel
from rce.world.building import build_portfolio, quantities, true_costs


@cache
def model():
    return CostModel(8)


def test_quantiles_are_ordered_and_cover_new_buildings():
    inside = []
    for b in build_portfolio(9)[:60]:
        p = tuple(m for m in ("roof", "basement") if not b.done.get(m))
        if not p:
            continue
        pred = model().predict(b, p)
        real = true_costs(b, p, 9)
        for m in p:
            assert pred[m][0.1] < pred[m][0.5] < pred[m][0.9]
            inside.append(pred[m][0.1] <= real[m] <= pred[m][0.9])
    assert 0.6 < np.mean(inside) < 0.97


def quote_for(b, p, lines):
    return Quote(b.id, p, lines)


def test_checker_finds_each_kind_of_problem():
    b = next(x for x in build_portfolio(9) if not x.done["roof"])
    p = ("roof", "basement")
    q = quantities(b, p)
    fair = {m: v / q[m] for m, v in true_costs(b, p, 9).items()}
    clean = [Line("1", "roof", round(q["roof"], 1), fair["roof"]), Line("2", "basement", round(q["basement"], 1), fair["basement"])]
    assert check(quote_for(b, p, clean), b, model()) == []
    inflated = [Line("1", "roof", q["roof"] * 1.4, fair["roof"], "inflated_quantity"), clean[1]]
    assert check(quote_for(b, p, inflated), b, model())[0].line == "1"
    pricey = [Line("1", "roof", q["roof"], fair["roof"] * 2.0, "price_outlier"), clean[1]]
    assert "unit price" in check(quote_for(b, p, pricey), b, model())[0].reason
    dup = [*clean, Line("3", "roof", clean[0].qty, clean[0].unit_price, "duplicate_line")]
    assert check(quote_for(b, p, dup), b, model())[0].line == "3"
    missing = check(quote_for(b, p, clean[:1]), b, model())
    assert missing[0].reason.startswith("in the agreed package")


def test_generated_quotes_score_consistently():
    rows = []
    for b in build_portfolio(9)[:8]:
        p = tuple(m for m in ("roof", "basement", "facade") if not b.done.get(m))
        rows += [score(q, check(q, b, model())) for q in (make_quote(b, p, true_costs(b, p, 9), 9, n) for n in range(15))]
    bad = [x for x in rows if x["anomaly"]]
    assert len(bad) > 20 and sum(x["caught"] for x in bad) / len(bad) > 0.7
    clean = [x for x in rows if not x["anomaly"]]
    assert sum(x["false_flags"] for x in clean) / sum(x["lines"] for x in clean) < 0.1
