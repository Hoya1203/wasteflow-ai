from __future__ import annotations

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["rules"] == 10
    assert body["scenarios"] == 3


def test_scenarios_list():
    r = client.get("/api/scenarios")
    assert r.status_code == 200
    ids = [s["id"] for s in r.json()["scenarios"]]
    assert ids == ["donga-campus-lunch", "gwangalli-banquet", "haemaji-night-market"]


def test_rules_and_factors_are_published():
    body = client.get("/api/rules").json()
    assert len(body["rules"]) == 10
    assert body["factors"]["meals_kg_per_meal"] == 0.45
    assert body["factors"]["processing_cost_krw_per_kg"] == 150


def test_plan_endpoint_returns_a_full_plan():
    r = client.post("/api/plan", json={"scenario_id": "gwangalli-banquet"})
    assert r.status_code == 200
    plan = r.json()
    assert plan["impact"]["surplus_kg"] == 80.3
    assert len(plan["decisions"]) == 14
    assert plan["ledger"]["verified"] is True
    assert plan["plan_id"].startswith("wf-")


def test_plan_is_reproducible_across_calls():
    a = client.post("/api/plan", json={"scenario_id": "gwangalli-banquet"}).json()
    b = client.post("/api/plan", json={"scenario_id": "gwangalli-banquet"}).json()
    assert a == b


def test_plan_can_be_fetched_by_id():
    created = client.post("/api/plan", json={"scenario_id": "haemaji-night-market"}).json()
    r = client.get(f"/api/plan/{created['plan_id']}")
    assert r.status_code == 200
    assert r.json()["scenario_id"] == "haemaji-night-market"


def test_unknown_scenario_is_404():
    assert client.post("/api/plan", json={"scenario_id": "nope"}).status_code == 404
    assert client.get("/api/plan/wf-missing").status_code == 404


def test_verify_accepts_a_good_chain():
    plan = client.post("/api/plan", json={"scenario_id": "gwangalli-banquet"}).json()
    r = client.post("/api/verify", json=plan["ledger"])
    assert r.status_code == 200
    assert r.json()["verified"] is True
    assert r.json()["message"] == "chain intact"


def test_verify_rejects_a_tampered_chain():
    plan = client.post("/api/plan", json={"scenario_id": "gwangalli-banquet"}).json()
    ledger = plan["ledger"]
    ledger["entries"][0]["qty_kg"] = 99.0
    r = client.post("/api/verify", json=ledger)
    assert r.status_code == 200
    assert r.json()["verified"] is False


def test_openapi_documents_the_contract():
    spec = client.get("/openapi.json").json()
    assert "/api/plan" in spec["paths"]
    assert spec["info"]["version"] == "1.0.0"
