from datetime import date, timedelta

import pytest
from sqlmodel import select

from data_sync import seed, store
from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.bioprofiles_DB.models import DailyMetric
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.users_DB.models import User

END = date(2026, 12, 4)


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def test_every_day_covers_the_whole_catalogue_with_plausible_values():
    for p in seed.PERSONAS:
        for back in range(30):
            m = seed.simulate_day(p, END - timedelta(days=back), back)
            assert set(m) == set(CATALOGUE)
            assert 240 <= m["sleep_duration_min"] <= 600 and m["steps"] >= 500
            assert 0 <= m["sleep_midpoint_min"] < 1440 and 0 <= m["wake_time_min"] < 1440
            assert all(0 <= m[k] <= 100 for k in ("sleep_score", "activity_score", "recovery_score",
                                                  "sleep_efficiency_pct", "sleep_spo2_pct"))
            assert m["workout_minutes"] == pytest.approx(
                sum(m[f"{k}_minutes"] for k in seed.EXERCISE_TYPES), abs=0.5)


def test_deterministic():
    p = seed.PERSONAS[0]
    assert seed.simulate_day(p, END, 0) == seed.simulate_day(p, END, 0)


def test_stories_show_up_in_the_data():
    def avg(key, metric, backs):
        p = next(p for p in seed.PERSONAS if p.key == key)
        return sum(seed.simulate_day(p, END - timedelta(days=b), b)[metric] for b in backs) / len(backs)
    early, late = range(28, 42), range(0, 7)
    assert avg("maya", "steps", late) > 1.15 * avg("maya", "steps", early)  # improves
    assert avg("sam", "workout_minutes", late) > 1.5 * avg("sam", "workout_minutes", early)  # overtrains
    assert avg("priya", "meditation_sessions", range(42)) > 0.5
    lows = [seed.simulate_day(seed.PERSONAS[5], END - timedelta(days=b), b)["recovery_score"]
            for b in range(42)]
    assert any(r <= 33 for r in lows)  # alex has excusable rest days


def test_seed_is_idempotent_and_clear_leaves_real_rows(engine):
    with session_scope(engine) as s:
        real = store.ensure_user(s, "sb-real", "Real")
        store.upsert_metrics(s, real, END, {"steps": 5000.0})
    first = seed.seed(engine, days=3, end=END)
    assert seed.seed(engine, days=3, end=END) == first
    with session_scope(engine) as s:
        demo = s.exec(select(User).where(User.sensorbio_user_id.startswith(seed.DEMO_PREFIX))).all()
        assert len(demo) == len(seed.PERSONAS)
        assert len(s.exec(select(DailyMetric)).all()) == first["rows"] + 1
        assert store.delete_simulated(s) == first["rows"]
    with session_scope(engine) as s:
        [left] = s.exec(select(DailyMetric)).all()
        assert (left.user_id, left.source) == (real, "sensorbio")


def test_days_validated(engine):
    with pytest.raises(ValueError):
        seed.seed(engine, days=0)
