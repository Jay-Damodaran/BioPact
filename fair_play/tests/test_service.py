import sys
import types
from datetime import date, timedelta

import pytest
from sqlmodel import select

from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.fair_play_DB.models import Flag
from DB.users_DB.models import User
from fair_play import service
from scoring_engine.tests.test_run_tiers import END, START, add_metric, add_users, make_pact


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


@pytest.fixture
def pact(engine):
    with session_scope(engine) as s:
        users = add_users(s, 4)
        pid = make_pact(s, users)
    return pid, users


@pytest.fixture
def fake_membership(monkeypatch):
    """Stands in for Reyan's pact_services.membership.remove."""
    removed = []
    pkg = types.ModuleType("pact_services")
    mod = types.ModuleType("pact_services.membership")
    mod.remove = lambda session, pact_id, user_id: removed.append((pact_id, user_id))
    pkg.membership = mod
    monkeypatch.setitem(sys.modules, "pact_services", pkg)
    monkeypatch.setitem(sys.modules, "pact_services.membership", mod)
    return removed


def outsider(engine) -> int:
    with session_scope(engine) as s:
        user = User(display_name="Outsider")
        s.add(user)
        s.flush()
        return user.id


def flag(engine, user_id, day=START):
    with session_scope(engine) as s:
        s.add(Flag(user_id=user_id, day=day, kind="spike", metric="steps"))


def test_detect_stores_flags_once_without_values(engine):
    with session_scope(engine) as s:
        [uid] = add_users(s, 1)
        add_metric(s, uid, "steps", {END: 75000.0})
    assert service.detect(engine, END)["new_flags"] == 1
    assert service.detect(engine, END)["new_flags"] == 0  # not duplicated
    with session_scope(engine) as s:
        f = s.exec(select(Flag)).one()
        assert (f.kind, f.metric, f.day) == ("impossible_value", "steps", END)


@pytest.mark.parametrize("reporter, reported, reason, message", [
    (0, 1, "made_up", "listed reasons"),
    (0, 0, "other", "yourself"),
])
def test_report_validation(engine, pact, reporter, reported, reason, message):
    pid, users = pact
    with session_scope(engine) as s, pytest.raises(service.FairPlayError, match=message):
        service.report(s, pid, users[reporter], users[reported], reason)


def test_only_members_can_report_and_only_once(engine, pact):
    pid, users = pact
    with session_scope(engine) as s, pytest.raises(service.FairPlayError, match="members"):
        service.report(s, pid, outsider(engine), users[0], "other")
    with session_scope(engine) as s:
        service.report(s, pid, users[1], users[0], "other")
    with session_scope(engine) as s, pytest.raises(service.FairPlayError, match="already"):
        service.report(s, pid, users[1], users[0], "other")


def test_reports_alone_never_remove(engine, pact, fake_membership):
    pid, users = pact
    with session_scope(engine) as s:
        results = [service.report(s, pid, r, users[0], "impossible_numbers") for r in users[1:]]
    assert not any(r.removed for r in results) and fake_membership == []


def test_flag_plus_half_of_others_reporting_removes(engine, pact, fake_membership):
    pid, users = pact
    flag(engine, users[0])
    with session_scope(engine) as s:
        first = service.report(s, pid, users[1], users[0], "impossible_numbers")
        second = service.report(s, pid, users[2], users[0], "sharing_band")  # 2 of 3 others
    assert not first.removed and second.removed
    assert fake_membership == [(pid, users[0])]


def test_flag_outside_pact_days_does_not_count(engine, pact, fake_membership):
    pid, users = pact
    flag(engine, users[0], day=START - timedelta(days=3))
    with session_scope(engine) as s:
        results = [service.report(s, pid, r, users[0], "other") for r in users[1:]]
    assert not any(r.removed for r in results)


def test_removal_pending_without_pact_services(engine, pact, monkeypatch):
    pid, users = pact
    monkeypatch.setitem(sys.modules, "pact_services", None)  # import fails
    flag(engine, users[0])
    with session_scope(engine) as s:
        service.report(s, pid, users[1], users[0], "other")
        result = service.report(s, pid, users[2], users[0], "other")
    assert result.removal_pending and not result.removed


def test_status_hides_details_from_others(engine, pact):
    pid, users = pact
    flag(engine, users[0])
    with session_scope(engine) as s:
        theirs = service.pact_status(s, pid, users[1])
        mine = service.pact_status(s, pid, users[0])
    assert theirs[users[0]] == {"under_review": True}
    assert mine[users[0]]["unusual"] == [{"day": START.isoformat(), "metric": "steps", "kind": "spike"}]
    assert theirs[users[1]]["unusual"] == [] and "unusual" not in theirs[users[2]]
    stranger = outsider(engine)
    with session_scope(engine) as s, pytest.raises(service.FairPlayError):
        service.pact_status(s, pid, stranger)
