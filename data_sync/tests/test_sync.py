from datetime import date, timedelta

import pytest
from sqlmodel import select

from data_sync.sync import days_to_fetch, sync_all
from data_sync.tests import fakes
from DB.bioprofiles_DB.models import DailyMetric
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.users_DB.models import User

TODAY = date(2026, 12, 5)
TZ = "America/Chicago"


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def last_n_days(n):
    return {TODAY - timedelta(days=i) for i in range(n)}


def metrics(engine, metric=None):
    with session_scope(engine) as s:
        query = select(DailyMetric)
        if metric:
            query = query.where(DailyMetric.metric == metric)
        return [(r.user_id, r.day, r.metric, r.value) for r in s.exec(query).all()]


def test_days_to_fetch_new_user_gets_full_window_newest_first():
    days = days_to_fetch(None, TODAY, days_back=3)
    assert days == [TODAY, TODAY - timedelta(days=1), TODAY - timedelta(days=2)]


def test_days_to_fetch_incremental_refetches_recent_days():
    days = days_to_fetch(TODAY - timedelta(days=1), TODAY, days_back=14, refetch_days=2)
    assert days == [TODAY, TODAY - timedelta(days=1), TODAY - timedelta(days=2)]


def test_days_to_fetch_never_goes_past_window():
    assert len(days_to_fetch(TODAY - timedelta(days=100), TODAY, days_back=5)) == 5


def test_sync_writes_metrics_and_users(engine):
    client = fakes.FakeClient({"sb-1": last_n_days(3)})
    report = sync_all(engine, client, today=TODAY, days_back=3, tz_name=TZ)
    assert (report.users_synced, report.days_with_data, report.errors) == (1, 3, 0)
    with session_scope(engine) as s:
        user = s.exec(select(User)).one()
        assert (user.sensorbio_user_id, user.display_name) == ("sb-1", "User sb-1")
    steps = metrics(engine, "steps")
    assert len(steps) == 3 and all(v == 8000 for *_, v in steps)
    assert report.rows_written == len(metrics(engine))


def test_sync_is_idempotent(engine):
    client = fakes.FakeClient({"sb-1": last_n_days(3)})
    sync_all(engine, client, today=TODAY, days_back=3, tz_name=TZ)
    first = len(metrics(engine))
    sync_all(engine, client, today=TODAY, days_back=3, tz_name=TZ)
    assert len(metrics(engine)) == first
    with session_scope(engine) as s:
        assert len(s.exec(select(User)).all()) == 1


def test_user_without_recent_data_is_skipped_early(engine):
    client = fakes.FakeClient({"sb-empty": set()})
    report = sync_all(engine, client, today=TODAY, days_back=14, tz_name=TZ)
    assert report.users_skipped == 1 and metrics(engine) == []
    days_called = {day for _, _, day in client.calls}
    assert len(days_called) == 3  # probed 3 days, not 14
    assert not [c for c in client.calls if c[0] == "calories"]


def test_calories_alone_do_not_count_as_worn(engine):
    client = fakes.FakeClient({"sb-1": {TODAY}})  # worn today only; calories exist every day
    sync_all(engine, client, today=TODAY, days_back=5, tz_name=TZ)
    assert {day for _, day, _, _ in metrics(engine)} == {TODAY}


def test_workouts_written_only_on_worn_days(engine):
    dec4_evening = fakes.ms(2026, 12, 5, 0)  # Dec 4, 18:00 CST
    client = fakes.FakeClient({"sb-1": {TODAY - timedelta(days=1), TODAY}},
                              workouts_ms={"sb-1": [dec4_evening, dec4_evening + 1]})
    sync_all(engine, client, today=TODAY, days_back=5, tz_name=TZ)
    workouts = {day: v for _, day, _, v in metrics(engine, "workouts")}
    minutes = {day: v for _, day, _, v in metrics(engine, "workout_minutes")}
    assert workouts == {TODAY - timedelta(days=1): 2, TODAY: 0}
    assert minutes == {TODAY - timedelta(days=1): 60, TODAY: 0}  # 2 x 1800 s active
    gym = {day: v for _, day, _, v in metrics(engine, "gym_sessions")}
    assert gym == {TODAY - timedelta(days=1): 2, TODAY: 0}


def test_endpoint_failures_are_counted_not_fatal(engine):
    client = fakes.FakeClient({"sb-1": last_n_days(2)}, fail={"sleep", "activities"})
    report = sync_all(engine, client, today=TODAY, days_back=2, tz_name=TZ)
    assert report.errors == 3  # 2 sleep days + activities
    assert metrics(engine, "steps") and not metrics(engine, "sleep_duration_min")
    assert not metrics(engine, "workouts")  # unknown, so not written as 0
