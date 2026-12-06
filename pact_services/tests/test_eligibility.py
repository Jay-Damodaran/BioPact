"""Goals relative to a person's normal need a usable normal (Jay's check_eligibility)."""
from datetime import timedelta

import pytest
from sqlmodel import delete

from DB.bioprofiles_DB.models import DailyMetric
from DB.pacts_DB.models import PactMode
from login_consent.db import local_today, session_scope
from pact_services import creation, invites, matchmaking, membership
from pact_services.errors import PactError
from pact_services.tests.helpers import add_rule, add_user, rule_json

TODAY = local_today()
PERCENT = rule_json("steps", target_kind="percent_of_baseline", target=110)


def _history(s, user, value, days=14, metric="steps"):
    for i in range(1, days + 1):
        s.add(DailyMetric(user_id=user, day=TODAY - timedelta(days=i), metric=metric,
                          value=value, source="test"))
    s.flush()


def test_no_normal_means_no_percent_of_normal_pact():
    with session_scope() as s:
        new = add_user(s, "New")
        rule = add_rule(s, rule=PERCENT)
        with pytest.raises(PactError) as e:
            creation.create_pact(s, new, rule, PactMode.SOLO, today=TODAY)
        assert e.value.status_code == 422 and "normal" in str(e.value)


def test_a_zero_normal_is_refused_but_a_real_one_is_fine():
    with session_scope() as s:
        idle, walker = add_user(s, "Idle"), add_user(s, "Walker")
        _history(s, idle, 0)
        _history(s, walker, 8000)
        rule = add_rule(s, rule=PERCENT)
        pact = creation.create_pact(s, walker, rule, PactMode.FRIENDS, today=TODAY)
        membership.join(s, pact.id, walker)
        code = invites.create(s, pact.id, walker).code
        with pytest.raises(PactError) as e:
            invites.accept(s, code, idle)
        assert "zero" in str(e.value)
        with pytest.raises(PactError):
            matchmaking.enqueue(s, idle, rule)
        matchmaking.enqueue(s, walker, rule)


def test_fixed_targets_need_no_normal():
    with session_scope() as s:
        new = add_user(s, "New")
        pact = creation.create_pact(s, new, add_rule(s), PactMode.SOLO, today=TODAY)
        membership.join(s, pact.id, new)


def test_matchmaking_skips_people_who_lost_their_normal():
    with session_scope() as s:
        rule = add_rule(s, rule=PERCENT)
        people = [add_user(s, f"P{i}") for i in range(5)]
        for p in people:
            _history(s, p, 9000)
            matchmaking.enqueue(s, p, rule)
        # One person's history disappears after queuing (e.g. data deleted).
        s.exec(delete(DailyMetric).where(DailyMetric.user_id == people[0]))
        s.flush()
        [pact_id] = matchmaking.run(s, TODAY)
        assert people[0] not in membership.member_ids(s, pact_id)
        assert len(membership.member_ids(s, pact_id)) == 4


def test_replayed_pacts_check_the_normal_before_their_start():
    """A pact dated in the past: the person needs a normal as it was then, not as it is now."""
    with session_scope() as s:
        late = add_user(s, "Late")
        _history(s, late, 8000, days=5)  # data only for the last 5 days
        rule = add_rule(s, rule=PERCENT)
        creation.create_pact(s, late, rule, PactMode.SOLO, today=TODAY)  # fine today
        with pytest.raises(PactError):  # but no normal yet two weeks ago
            creation.create_pact(s, late, rule, PactMode.SOLO, today=TODAY - timedelta(days=14))
        walker = add_user(s, "Walker")
        _history(s, walker, 8000, days=40)
        old = creation.create_pact(s, walker, rule, PactMode.FRIENDS, today=TODAY - timedelta(days=14))
        with pytest.raises(PactError):
            membership.join(s, old.id, late)
        membership.join(s, old.id, walker)
