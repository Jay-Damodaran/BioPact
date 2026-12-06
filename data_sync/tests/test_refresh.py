import threading
from datetime import date, timedelta

import pytest
from sqlmodel import select

from data_sync import refresh as refresh_module
from data_sync.refresh import refresh
from data_sync.tests import fakes
from DB.bioprofiles_DB.models import DailyMetric, UserTier
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope

TODAY = date(2026, 12, 5)


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def no_key():
    raise RuntimeError("SENSORBIO_ORG_API_KEY is not set.")


def test_refresh_syncs_then_scores_and_tiers(engine):
    days = {TODAY - timedelta(days=i) for i in range(1, 8)}
    report = refresh(engine, lambda: fakes.FakeClient({"sb1": days, "sb2": days}), today=TODAY)
    assert report.sync_note == "ok" and report.sync.users_synced == 2
    assert report.as_of == TODAY - timedelta(days=1)
    assert report.pacts == {"scored": 0, "skipped": 0}
    assert report.tiers == 2  # enough days for a tier
    with session_scope(engine) as s:
        assert s.exec(select(DailyMetric)).first() is not None
        assert len(s.exec(select(UserTier)).all()) == 2


def test_no_api_key_skips_sync_but_still_scores(engine):
    report = refresh(engine, no_key, today=TODAY)
    assert (report.sync, report.sync_note) == (None, "skipped: no API key")
    assert report.pacts == {"scored": 0, "skipped": 0}


def test_sync_failure_does_not_stop_scoring(engine):
    class Broken:
        def user_ids(self):
            raise ValueError("boom")
    report = refresh(engine, Broken, today=TODAY)
    assert report.sync_note == "failed: ValueError" and report.pacts is not None


def test_only_one_refresh_at_a_time(engine):
    refresh_module._lock.acquire()
    try:
        assert refresh(engine, no_key, today=TODAY) is None
    finally:
        refresh_module._lock.release()


def test_background_loop_stops(monkeypatch):
    calls = []
    monkeypatch.setattr(refresh_module, "FIRST_REFRESH_DELAY_S", 0)
    monkeypatch.setattr(refresh_module, "refresh", lambda: calls.append(1))
    stop = refresh_module.start_background_refresh(every_s=0.01)
    deadline = threading.Event()
    deadline.wait(0.2)
    stop.set()
    assert calls  # ran at least once, and set() ends the thread


def test_sync_routes_need_a_signed_in_user(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from data_sync import routes
    monkeypatch.setattr(routes, "refresh", lambda: None)
    app = FastAPI()
    app.include_router(routes.router)
    client = TestClient(app)
    assert client.post("/api/sync").status_code == 401
    assert client.get("/api/sync").status_code == 401
    assert client.get("/api/sync", headers={"X-User-Id": "1"}).status_code == 200
