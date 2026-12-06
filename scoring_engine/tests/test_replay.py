from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.users_DB.models import User
from scoring_engine import replay, routes
from scoring_engine.tests.test_run_tiers import add_metric

END = date(2026, 12, 4)
DAYS = [END - timedelta(days=i) for i in range(6)]
HISTORY = [END - timedelta(days=i) for i in range(6, 20)]


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    with session_scope(eng) as s:
        people = [User(display_name="Real Name A", sensorbio_user_id="sb-a"),
                  User(display_name="Real Name B", sensorbio_user_id="sb-b"),
                  User(display_name="Maya (demo)", sensorbio_user_id="demo:maya")]
        s.add_all(people)
        s.flush()
        a, b, maya = (p.id for p in people)
        add_metric(s, a, "steps", {**{d: 15000.0 for d in HISTORY}, **{d: 15500.0 for d in DAYS}})  # high, flat
        add_metric(s, b, "steps", {**{d: 4000.0 + (i % 3) * 200 for i, d in enumerate(HISTORY)},
                                   **{d: 7000.0 for d in DAYS}})  # low, improving
        add_metric(s, maya, "steps", {d: 5000.0 for d in DAYS})
    return eng


def test_raw_and_improvement_crown_different_winners_and_hide_names(engine):
    out = replay.season_replay(engine, "steps", 6, END)
    assert out["winners"]["raw"] == ["Participant 1"] and out["winners"]["improvement"] == ["Participant 2"]
    assert out["winners_differ"] and out["people"] == 2
    assert "Real Name" not in str(out) and "Maya" not in str(out)  # pseudonyms; demo off
    raw = out["rankings"]["raw"][0]
    assert raw["unit"] == "steps per day" and raw["total"] == 15500.0
    assert out["rankings"]["completion"][0]["unit"] == "% of goal"


def test_demo_people_can_be_included(engine):
    out = replay.season_replay(engine, "steps", 6, END, include_demo=True)
    assert out["people"] == 3 and any(r["name"] == "Maya (demo)" for r in out["rankings"]["raw"])


def test_only_presets_and_sane_windows(engine):
    with pytest.raises(ValueError, match="goal"):
        replay.season_replay(engine, "resting_hrv_ms", 6, END)
    with pytest.raises(ValueError, match="days"):
        replay.season_replay(engine, "steps", 1, END)


def test_private_metric_totals_are_never_shown():
    spec = replay.parse_rule(replay._rule("recovery_score", 50, "t"))
    assert replay._shown_total(spec, replay.RankingMode.RAW, 70.0) == {"total": None, "unit": None}


def test_routes_need_login_and_reject_unknown_goals(engine, monkeypatch):
    monkeypatch.setattr(routes, "get_engine", lambda: engine)
    app = FastAPI()
    app.include_router(routes.router)
    client = TestClient(app)
    assert client.get("/replay").status_code == 401
    assert client.get("/replay/goals", headers={"X-User-Id": "1"}).json()["steps"] == "8,000 steps a day"
    assert client.get("/replay?goal=hrv", headers={"X-User-Id": "1"}).status_code == 422
