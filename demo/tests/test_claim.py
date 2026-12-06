from datetime import date, timedelta

import pytest
from sqlmodel import select

from data_sync import seed
from data_sync.store import ensure_user, upsert_metrics
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.pacts_DB.models import Pact, PactMember
from DB.users_DB.models import Consent
from demo import claim_account, seed_pacts
from login_consent import service as login

ANCHOR = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setattr(claim_account.configs, "DEMO_MODE", True)


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    seed_pacts.use_engine_everywhere(eng)
    seed.seed(eng, days=42, end=ANCHOR - timedelta(days=1))
    with session_scope(eng) as s:
        for n, name in enumerate(["Jay Example", "Riley Sample", "Jamie Test", "Sky Person"]):
            uid = ensure_user(s, f"sb-{n}", name)
            for i in range(1, 30):
                upsert_metrics(s, uid, ANCHOR - timedelta(days=i), {"steps": 6000.0 + 900 * n + 250 * (i % 5)})
    return eng


def test_claim_needs_one_clear_match(engine):
    with session_scope(engine) as s:
        with pytest.raises(claim_account.ClaimError, match="2 participants"):
            claim_account.find_participant(s, "ja")  # Jay and Jamie
        with pytest.raises(claim_account.ClaimError, match="No participant"):
            claim_account.find_participant(s, "maya")  # demo people can't be claimed
        with pytest.raises(claim_account.ClaimError, match="8"):
            claim_account.claim(s, "jay ex", "jay@example.com", "short")


def test_claimed_person_logs_in_and_is_in_the_real_pact(engine):
    with session_scope(engine) as s:
        uid, email = claim_account.claim(s, "Jay Ex", "Jay@Example.com", "a-good-password")
        assert email == "jay@example.com"
        assert login.log_in(s, email, "a-good-password") == uid
        consent = s.exec(select(Consent).where(Consent.user_id == uid)).one()
        assert consent.share_progress and not consent.share_raw_values
    outcomes = {o.key: o for o in seed_pacts.seed_pacts(engine, ANCHOR)}
    real = outcomes["real-week-steps"]
    assert real.pact_id and "settled" in real.note
    with session_scope(engine) as s:
        members = set(s.exec(select(PactMember.user_id).where(PactMember.pact_id == real.pact_id)))
        demo = set(seed_pacts._demo_ids(s).values())
        assert uid in members and not members & demo


def test_reruns_line_up_after_new_data_syncs(engine):
    first = seed_pacts.seed_pacts(engine, ANCHOR)
    with session_scope(engine) as s:  # a new day of real data moves the default anchor
        upsert_metrics(s, ensure_user(s, "sb-0", "Jay Example"), ANCHOR, {"steps": 7000.0})
    again = seed_pacts.seed_pacts(engine)
    assert [o.pact_id for o in again] == [o.pact_id for o in first]
    with session_scope(engine) as s:
        assert len(s.exec(select(Pact)).all()) == len(seed_pacts.PLANS)


def test_claiming_is_refused_outside_demo_mode(engine, monkeypatch):
    monkeypatch.setattr(claim_account.configs, "DEMO_MODE", False)
    with session_scope(engine) as s:
        with pytest.raises(claim_account.ClaimError, match="DEMO_MODE"):
            claim_account.claim(s, "Jay Ex", "jay@example.com", "a-good-password")
