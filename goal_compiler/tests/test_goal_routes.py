from datetime import timedelta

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


def _user_with_steps(engine, steps_by_days_ago):
    from sqlmodel import Session

    from DB.bioprofiles_DB.models import DailyMetric
    from DB.users_DB.models import User
    from scoring_engine.run import yesterday

    with Session(engine) as s:
        user = User(display_name="Test person")
        s.add(user)
        s.flush()
        s.add_all([DailyMetric(user_id=user.id, day=yesterday() - timedelta(days=ago), metric="steps", value=v)
                   for ago, v in steps_by_days_ago.items()])
        s.commit()
        return user.id


def test_preview_uses_the_scoring_engine(client, fake_agent, goal_db):
    fake_agent.rules = [make_rule(kind="absolute", target=8000, rest=False)]
    rid = client.post("/goals/compile", json={"goal_text": "walk 8000 steps"}).json()["rule_id"]
    user_id = _user_with_steps(goal_db, {0: 9000, 1: 5000, 2: 8500})  # 3 days with data, 2 met
    resp = client.post(f"/goals/{rid}/preview", json={"days": 7}, headers={"X-User-Id": str(user_id)})
    out = resp.json()
    assert resp.status_code == 200, out
    assert len(out["days"]) == 7 and out["mode"] == "completion"
    assert out["summary"]["days_met"] == 2 and out["summary"]["days_with_data"] == 3
    assert out["eligibility_problems"] == []  # a fixed target needs no normal


def test_preview_says_when_a_relative_goal_wont_work(client, fake_agent, goal_db):
    fake_agent.rules = [make_rule(kind="percent_of_baseline", target=110, rest=False)]
    rid = client.post("/goals/compile", json={"goal_text": "walk 10% more"}).json()["rule_id"]
    user_id = _user_with_steps(goal_db, {0: 9000, 1: 5000})  # 2 days: too few for a normal
    out = client.post(f"/goals/{rid}/preview", json={"days": 7}, headers={"X-User-Id": str(user_id)}).json()
    assert len(out["eligibility_problems"]) == 1 and "normal" in out["eligibility_problems"][0]
    assert len(out["days"]) == 7  # still scored, so the person sees their days


def test_preview_needs_a_user_and_a_trackable_goal(client, fake_agent):
    fake_agent.rules = [make_rule(), make_rule(status="not_measurable")]
    rid = client.post("/goals/compile", json={"goal_text": "move more"}).json()["rule_id"]
    assert client.post(f"/goals/{rid}/preview", json={}).status_code == 401
    bad = client.post("/goals/compile", json={"goal_text": "drink water"}).json()["rule_id"]
    assert client.post(f"/goals/{bad}/preview", json={}, headers={"X-User-Id": "1"}).status_code == 422


def test_ranking_modes(client):
    assert [m["id"] for m in client.get("/goals/ranking-modes").json()] == ["completion", "improvement", "raw"]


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
    assert len(client.get("/goals").json()) == 11
