from functools import cache

from fastapi.testclient import TestClient

from rce.api.app import create_app


@cache
def client():
    return TestClient(create_app())


def test_health_and_metrics():
    assert client().get("/healthz").json()["reader"] == "simulated"
    assert "rce_cases_total" in client().get("/metrics").text


def test_demo_case_returns_a_cited_priced_recommendation():
    r = client().get("/v1/demo/cases/1/5").json()
    assert set(r["recommendation"]) >= {"package", "capex", "subsidy", "npv", "class_after"}
    assert all(v["source"] for v in r["fields"].values())
    assert r["trace"] and r["model_eur"] >= 0
    assert client().get("/v1/demo/cases/1/999").status_code == 404


def test_quote_check_needs_an_open_case():
    assert (
        client()
        .post("/v1/quotes/check", json={"case_id": "nope", "package": ["roof"], "lines": [{"measure": "roof", "qty": 1, "unit_price": 1}]})
        .status_code
        == 404
    )
    r = client().get("/v1/demo/cases/1/7").json()
    pkg = r["recommendation"]["package"] or ["roof"]
    out = (
        client()
        .post(
            "/v1/quotes/check",
            json={"case_id": r["case_id"], "package": pkg, "lines": [{"measure": m, "qty": 5000, "unit_price": 100} for m in pkg]},
        )
        .json()
    )
    assert out["findings"]


def test_rules_answer_cites_or_refuses():
    assert (
        client().get("/v1/rules/answer", params={"q": "Is there still an efficiency bonus for heat pumps?"}).json()["cited"]
        == "beg-heating"
    )
    assert client().get("/v1/rules/answer", params={"q": "What is the VAT rate on solar panels for flats?"}).json()["cited"] is None


def test_real_documents_need_live_mode():
    body = {"rent_eur_m2": 8.0, "documents": [{"kind": "photos", "media_type": "image/jpeg", "data_b64": "AAAA"}]}
    assert client().post("/v1/cases", json=body).status_code == 409
    assert client().post("/v1/cases", json={**body, "rent_eur_m2": 0}).status_code == 422
