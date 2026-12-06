from datetime import date, timedelta

import pytest
from sqlmodel import select

from data_sync import seed
from data_sync.store import ensure_user, upsert_metrics
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.pacts_DB.models import Pact, PactMember, PactStatus
from DB.scores_DB.models import PactStanding
from DB.users_DB.models import Consent
from demo import seed_pacts as demo

ANCHOR = date(2026, 12, 5)


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    seed.seed(eng, days=42, end=ANCHOR - timedelta(days=1))
    with session_scope(eng) as s:  # two real participants with steps and sleep
        for n in range(2):
            uid = ensure_user(s, f"sb-{n}", f"Real {n}")
            for i in range(1, 21):
                upsert_metrics(s, uid, ANCHOR - timedelta(days=i),
                               {"steps": 7000.0 + 500 * n + 100 * (i % 4), "sleep_duration_min": 430.0})
    return eng


def test_creates_every_pact_once_and_scores_them(engine):
    first = demo.seed_pacts(engine, ANCHOR)
    assert all(o.pact_id for o in first), [o.note for o in first]
    again = demo.seed_pacts(engine, ANCHOR)
    assert [o.pact_id for o in again] == [o.pact_id for o in first]
    assert all(o.note == "already there" for o in again if o.key != "maya-won-steps")
    with session_scope(engine) as s:
        pacts = s.exec(select(Pact)).all()
        assert len(pacts) == len(demo.PLANS)
        assert {p.status for p in pacts} == {PactStatus.ACTIVE, PactStatus.ENDED}
        assert all(s.exec(select(PactStanding).where(PactStanding.pact_id == p.id)).first() for p in pacts)


def test_real_people_join_with_raw_sharing_off_and_never_in_the_race(engine):
    outcomes = {o.key: o for o in demo.seed_pacts(engine, ANCHOR)}
    with session_scope(engine) as s:
        real = {c.user_id: c for c in s.exec(select(Consent))
                if c.user_id not in demo._demo_ids(s).values()}
        assert real and not any(c.share_raw_values for c in real.values())
        race = {m.user_id for m in s.exec(select(PactMember).where(
            PactMember.pact_id == outcomes["gym-race"].pact_id))}
        assert not race & set(real)
        showdown = {m.user_id for m in s.exec(select(PactMember).where(
            PactMember.pact_id == outcomes["steps-showdown"].pact_id))}
        assert set(real) <= showdown


def test_without_demo_people_it_explains_instead_of_failing():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    outcomes = demo.seed_pacts(eng, ANCHOR)
    assert all(o.pact_id is None for o in outcomes)
    assert all("data_sync.seed" in o.note for o in outcomes if o.key != "real-week-steps")
    assert "not enough real participants" in outcomes[-1].note
