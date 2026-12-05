import sys
import types

import pytest
from goal_helpers import make_rule
from fastapi import FastAPI
from fastapi.testclient import TestClient

from goal_compiler import routes, service
from goal_compiler.agent.llm import AgentUnavailable


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_metrics(client):
    ids = {m["id"] for m in client.get("/goals/metrics").json()}
    assert {"steps", "sleep_midpoint_min", "resting_hrv_ms"} <= ids


def test_compile_approve_reject(client, fake_agent):
    fake_agent.rules = [make_rule()]
    body = client.post("/goals/compile", json={"goal_text": "move more"}).json()
    assert body["source"] == "compiled" and body["user_approved"] is None
    rid = body["rule_id"]
    assert client.post(f"/goals/{rid}/approve").json()["user_approved"] is True
    assert client.post(f"/goals/{rid}/reject", json={"reason": "too hard"}).json()["user_approved"] is False
    assert client.get(f"/goals/{rid}").status_code == 200
    assert client.get("/goals/999").status_code == 404


def test_compile_errors(client, fake_agent):
    assert client.post("/goals/compile", json={"goal_text": ""}).status_code == 422
    fake_agent.rules = [AgentUnavailable("no key")]
    resp = client.post("/goals/compile", json={"goal_text": "walk more"})
    assert resp.status_code == 503 and "unavailable" in resp.json()["detail"]


def test_preview_waits_for_scoring_engine(client, fake_agent, monkeypatch):
    fake_agent.rules = [make_rule()]
    rid = client.post("/goals/compile", json={"goal_text": "move more"}).json()["rule_id"]
    # scoring_engine exists but doesn't have the functions yet
    monkeypatch.setitem(sys.modules, "scoring_engine", types.ModuleType("scoring_engine"))
    assert client.post(f"/goals/{rid}/preview", json={"user_id": "u1"}).status_code == 503


def test_preview_with_scoring_engine(client, fake_agent, monkeypatch):
    fake_agent.rules = [make_rule()]
    rid = client.post("/goals/compile", json={"goal_text": "move more"}).json()["rule_id"]
    fake_se = types.ModuleType("scoring_engine")
    fake_se.get_daily_values = lambda user_id, days: [
        {"date": "2026-12-01", "steps": 9000}, {"date": "2026-12-02", "steps": 5000}]
    fake_se.get_baselines = lambda user_id: {"steps": 8000}
    monkeypatch.setitem(sys.modules, "scoring_engine", fake_se)
    out = client.post(f"/goals/{rid}/preview", json={"user_id": "u1", "days": 14}).json()
    assert out["summary"]["days_met"] == 1 and len(out["days"]) == 2


def test_debrief_endpoint_falls_back_to_template(client, fake_agent):
    fake_agent.debriefs = [AgentUnavailable("no key")]
    facts = {
        "pact_title": "Steps", "goal_summary": "Beat your normal.", "period_days": 7, "days_with_data": 6,
        "days_met": 5, "days_required": 5, "completion_percent": 100, "longest_streak": 3,
        "comeback_days": 1, "rest_days": 0, "outcome": "completed", "team_result": "solo", "metrics": [],
    }
    out = client.post("/goals/debrief", json=facts).json()
    assert out["source"] == "template" and out["debrief"]["headline"]


def test_seeded_goals_listed(client):
    service.seed_saved_rules()
    assert len(client.get("/goals").json()) == 8
