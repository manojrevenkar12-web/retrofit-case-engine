from rce.agent.case import CaseAgent, Options, coerce, normalise
from rce.extract.reading import Call, Reading
from rce.extract.simulated import SimulatedModel
from rce.underwrite.costmodel import CostModel
from rce.world.building import build_portfolio
from rce.world.documents import Document, Shown, documents, truth_fields
from tests.test_world import flat


def r(field, value, unit, ev="p1", conf=0.9, doc="d"):
    return Reading(field, value, unit, ev, conf, doc)


def test_units_are_normalised_in_code():
    assert abs(normalise(r("living_area", 1250, "m² AN")) - 1000) < 1e-6
    assert abs(normalise(r("living_area", 1280, "m² BGF")) - 1000) < 1e-6
    assert abs(normalise(r("annual_kwh", 1000, "m³ gas")) - 10300) < 1e-6
    assert coerce("living_area", "1.250,5") == 1250.5
    assert coerce("windows_done", "ja") is True


class Scripted:
    """Returns fixed readings; strong re-reads return the corrected value."""

    def __init__(self, fast, strong):
        self.fast, self.strong, self.calls = fast, strong, []

    def read(self, doc, tier, ask, salt=""):
        self.calls.append((doc.id, tier))
        src = self.fast if tier == "fast" else self.strong
        return [x for x in src.get(doc.id, [])], Call("m", tier, 0.01, 1.0, doc.id)


def docs2():
    return [
        Document("cert", "energy_certificate", 1.0, {"living_area": Shown(875, "m² AN", "p1")}),
        Document("plan", "floor_plan", 1.0, {"living_area": Shown(700, "m² Wohnfläche", "legend")}),
    ]


def test_disagreeing_documents_get_a_strong_reread_then_a_review():
    b = flat()
    truth = truth_fields(b)
    fast = {"cert": [r("living_area", 875, "m² AN", doc="cert")], "plan": [r("living_area", 900, "m² Wohnfläche", doc="plan")]}
    strong = {"cert": [r("living_area", 875, "m² AN", doc="cert")], "plan": [r("living_area", 950, "m² Wohnfläche", doc="plan")]}
    reader = Scripted(fast, strong)
    res = CaseAgent(reader, None, 1, Options(cost_model=False, request_docs=False)).run(b, docs2(), truth)
    assert ("plan", "strong") in reader.calls
    assert res.values["living_area"].status == "reviewed" and res.reviews == 1


def test_strong_reread_settles_a_misread():
    b = flat()
    fast = {"cert": [r("living_area", 875, "m² AN", doc="cert")], "plan": [r("living_area", 7000, "m² Wohnfläche", doc="plan")]}
    strong = {"cert": [r("living_area", 875, "m² AN", doc="cert")], "plan": [r("living_area", 700, "m² Wohnfläche", doc="plan")]}
    res = CaseAgent(Scripted(fast, strong), None, 1, Options(cost_model=False, request_docs=False)).run(b, docs2(), truth_fields(b))
    assert res.reviews == 0 and abs(res.values["living_area"].value - 700) < 1


def test_values_without_evidence_are_dropped():
    b = flat()
    fast = {"cert": [r("year_built", 1971, "year", ev=None, doc="cert")]}
    res = CaseAgent(Scripted(fast, fast), None, 1, Options(cost_model=False, request_docs=False)).run(b, docs2()[:1], truth_fields(b))
    assert res.values["year_built"].status == "estimated"


def test_live_case_without_truth_waits_for_review():
    b = flat()
    fast = {"cert": [r("units", 10, "flats", doc="cert")], "plan": [r("units", 14, "flats", doc="plan")]}
    res = CaseAgent(Scripted(fast, fast), None, 1, Options(cost_model=False, request_docs=False)).run(b, docs2(), {})
    assert res.values["units"].status == "needs_review"


def test_full_case_on_a_simulated_building_cites_its_sources():
    b = build_portfolio(6)[0]
    res = CaseAgent(SimulatedModel(6), CostModel(6), 6, Options()).run(b, documents(b, 6), truth_fields(b))
    assert res.best.npv >= max(c.npv for c in res.cases) - 1e-6
    for v in res.values.values():
        assert v.source
    assert res.trace.eur > 0 and res.trace.counts()["read"] == len(documents(b, 6))
