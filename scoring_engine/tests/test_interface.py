from datetime import date, timedelta

import pytest
from sqlmodel import select

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.scores_DB.models import DailyScore
from scoring_engine import interface
from scoring_engine.rule_adapter import RuleError
from scoring_engine.tests.helpers import cond, rule
from scoring_engine.tests.test_run_tiers import add_metric, add_users

AS_OF = date(2026, 12, 4)
LAST_14 = [AS_OF - timedelta(days=i) for i in range(14)]
HISTORY = [AS_OF - timedelta(days=i) for i in range(14, 42)]


@pytest.fixture
def setup():
    engine = get_engine(IN_MEMORY)
    init_db(engine)
    with session_scope(engine) as s:
        [uid] = add_users(s, 1)
        add_metric(s, uid, "steps", {d: 8000.0 for d in HISTORY})
        add_metric(s, uid, "steps", {d: (9000.0 if i % 2 else 7000.0) for i, d in enumerate(LAST_14)})
        add_metric(s, uid, "recovery_score", {AS_OF: 20.0, AS_OF - timedelta(days=1): 70.0})
    return engine, uid


def test_daily_values_oldest_first_with_every_metric(setup):
    engine, uid = setup
    rows = interface.get_daily_values(str(uid), 3, engine=engine, as_of=AS_OF)
    assert [r["date"] for r in rows] == ["2026-12-02", "2026-12-03", "2026-12-04"]
    assert set(rows[0]) == {"date", *CATALOGUE}
    assert rows[-1]["steps"] == 7000.0 and rows[-1]["sleep_duration_min"] is None


def test_baselines_and_low_recovery(setup):
    engine, uid = setup
    assert interface.get_baselines(uid, engine=engine, as_of=AS_OF)["steps"] == 8000.0
    assert "sleep_duration_min" not in interface.get_baselines(uid, engine=engine, as_of=AS_OF)
    assert interface.get_low_recovery_dates(uid, 7, engine=engine, as_of=AS_OF) == ["2026-12-04"]


def test_preview_matches_pact_scoring_and_writes_nothing(setup):
    engine, uid = setup
    goal = rule(cond("steps", "at_least", 110, "percent_of_baseline"), days_required=3)
    out = interface.preview(goal, str(uid), 14, engine=engine, as_of=AS_OF)
    assert out["mode"] == "completion"
    assert len(out["days"]) == 14 and out["days"][-1]["date"] == "2026-12-04"
    assert out["summary"]["days_met"] == 7  # 9000 >= 110% of 8000 on alternate days
    assert out["summary"]["total"] == 1.0  # 7 met, 6 required in 14 days
    with session_scope(engine) as s:
        assert s.exec(select(DailyScore)).first() is None


@pytest.mark.parametrize("bad", [0, 91, "7", True])
def test_bad_day_counts_rejected(setup, bad):
    engine, uid = setup
    with pytest.raises(ValueError, match="days must be"):
        interface.get_daily_values(uid, bad, engine=engine, as_of=AS_OF)


def test_bad_user_and_bad_rule(setup):
    engine, uid = setup
    with pytest.raises(ValueError, match="Unknown user"):
        interface.get_baselines("abc", engine=engine, as_of=AS_OF)
    with pytest.raises(RuleError):
        interface.preview(rule(cond("happiness")), uid, engine=engine, as_of=AS_OF)
    assert interface.get_daily_values(uid + 99, 1, engine=engine, as_of=AS_OF)[0]["steps"] is None


def test_eligibility_for_relative_goals(setup):
    engine, uid = setup
    percent_steps = rule(cond("steps", "at_least", 110, "percent_of_baseline"))
    fixed = rule(cond("meditation_minutes", "at_least", 10))
    percent_meditation = rule(cond("meditation_minutes", "at_least", 120, "percent_of_baseline"))
    regular_bedtime = rule(cond("sleep_midpoint_min", "within", 45, "distance_from_baseline"))
    check = lambda r: interface.check_eligibility(r, uid, engine=engine, as_of=AS_OF)
    assert check(percent_steps) == [] and check(fixed) == []
    [no_data] = check(percent_meditation)
    assert "don't know your normal" in no_data
    assert "don't know your normal" in check(regular_bedtime)[0]
    with session_scope(engine) as s:
        add_metric(s, uid, "meditation_minutes", {d: 0.0 for d in LAST_14})
    [zero] = check(percent_meditation)
    assert "is zero" in zero and not any(ch.isdigit() for ch in zero)
