from datetime import date, datetime, timedelta, timezone

import pytest

from DB.bioprofiles_DB.models import UserTier
from DB.pacts_DB.models import MemberStatus, PactMode, PactStatus, RankingMode
from DB.scores_DB.models import DailyScore, PactStanding
from login_consent.db import session_scope
from pact_services import (
    creation, invites, lifecycle, matchmaking, membership, settlement, store,
)
from pact_services.errors import PactError
from pact_services.tests.helpers import TODAY, add_rule, add_user


def _solo(session, user, rule):
    pact = creation.create_pact(session, user, rule, PactMode.SOLO, today=TODAY)
    membership.join(session, pact.id, user)
    return pact


def _friends(session, user, rule, size=3):
    pact = creation.create_pact(session, user, rule, PactMode.FRIENDS, today=TODAY, max_members=size)
    membership.join(session, pact.id, user)
    return pact


# --- creation -----------------------------------------------------------------

def test_solo_pact_starts_today_and_lasts_a_week():
    with session_scope() as s:
        ana, rule = add_user(s), add_rule(s)
        pact = _solo(s, ana, rule)
        assert pact.max_members == 1
        assert (pact.start_date, pact.end_date) == (TODAY, TODAY + timedelta(days=6))
        assert lifecycle.start_if_due(s, pact, TODAY)
        assert pact.status == PactStatus.ACTIVE


def test_friend_pact_starts_tomorrow_so_friends_can_join():
    with session_scope() as s:
        pact = _friends(s, add_user(s), add_rule(s))
        assert pact.start_date == TODAY + timedelta(days=1)
        assert not lifecycle.start_if_due(s, pact, TODAY)


@pytest.mark.parametrize("measurable,approved", [(False, True), (True, False)])
def test_untrackable_or_rejected_goals_cannot_become_pacts(measurable, approved):
    with session_scope() as s:
        ana = add_user(s)
        rule = add_rule(s, measurable=measurable, approved=approved)
        with pytest.raises(PactError):
            creation.create_pact(s, ana, rule, PactMode.SOLO, today=TODAY)


def test_missing_goal_is_404():
    with session_scope() as s:
        with pytest.raises(PactError) as e:
            creation.create_pact(s, add_user(s), 999, PactMode.SOLO, today=TODAY)
        assert e.value.status_code == 404


# --- membership ---------------------------------------------------------------

def test_join_needs_consent():
    with session_scope() as s:
        pact = _friends(s, add_user(s), add_rule(s))
        no_consent = add_user(s, "Bo", consent=False)
        with pytest.raises(PactError) as e:
            membership.join(s, pact.id, no_consent)
        assert e.value.status_code == 403


def test_pact_fills_up_and_leaving_frees_a_spot():
    with session_scope() as s:
        ana = add_user(s)
        pact = _friends(s, ana, add_rule(s), size=2)
        bo, cy = add_user(s, "Bo"), add_user(s, "Cy")
        membership.join(s, pact.id, bo)
        with pytest.raises(PactError):
            membership.join(s, pact.id, cy)
        membership.leave(s, pact.id, bo)
        membership.join(s, pact.id, cy)
        assert sorted(membership.member_ids(s, pact.id)) == sorted([ana, cy])


def test_removed_member_cannot_rejoin():
    with session_scope() as s:
        pact = _friends(s, add_user(s), add_rule(s))
        bo = add_user(s, "Bo")
        membership.join(s, pact.id, bo)
        membership.remove(s, pact.id, bo)
        with pytest.raises(PactError):
            membership.join(s, pact.id, bo)


def test_is_member_accepts_string_ids():
    with session_scope() as s:
        ana = add_user(s)
        pact_id = _solo(s, ana, add_rule(s)).id
    assert membership.is_member(str(pact_id), str(ana))
    assert not membership.is_member(pact_id, 12345)
    assert not membership.is_member("abc", ana)


# --- invites ------------------------------------------------------------------

def test_invite_code_lets_a_friend_join_once():
    with session_scope() as s:
        ana, bo, cy = add_user(s), add_user(s, "Bo"), add_user(s, "Cy")
        pact = _friends(s, ana, add_rule(s))
        invite = invites.create(s, pact.id, ana)
        assert len(invite.code) == invites.CODE_LENGTH
        joined = invites.accept(s, invite.code.lower(), bo)  # codes aren't case-sensitive
        assert joined.id == pact.id
        invites.accept(s, invite.code, bo)  # same person again is fine
        with pytest.raises(PactError) as e:
            invites.accept(s, invite.code, cy)
        assert e.value.status_code == 410


def test_expired_invite_is_refused():
    with session_scope() as s:
        ana, bo = add_user(s), add_user(s, "Bo")
        pact = _friends(s, ana, add_rule(s))
        invite = invites.create(s, pact.id, ana)
        later = datetime.now(timezone.utc) + invites.VALID_FOR + timedelta(minutes=1)
        with pytest.raises(PactError):
            invites.accept(s, invite.code, bo, now=later)


def test_only_members_of_open_friend_pacts_can_invite():
    with session_scope() as s:
        ana, bo = add_user(s), add_user(s, "Bo")
        rule = add_rule(s)
        with pytest.raises(PactError):
            invites.create(s, _solo(s, ana, rule).id, ana)
        with pytest.raises(PactError):
            invites.create(s, _friends(s, ana, rule).id, bo)


# --- matchmaking --------------------------------------------------------------

@pytest.mark.parametrize("n,sizes", [(3, []), (4, [4]), (6, [6]), (7, [6]), (9, [5, 4]),
                                     (12, [6, 6]), (13, [5, 4, 4])])
def test_group_sizes(n, sizes):
    assert matchmaking.group_sizes(n) == sizes


def test_matchmaking_groups_similar_tiers_into_pacts():
    with session_scope() as s:
        rule = add_rule(s)
        people = []
        for i, tier in enumerate([1, 1, 2, 2, 5, 5, 5, 5]):
            uid = add_user(s, f"P{i}")
            s.add(UserTier(user_id=uid, as_of=TODAY, tier=tier))
            s.flush()
            matchmaking.enqueue(s, uid, rule)
            people.append(uid)
        matchmaking.enqueue(s, people[0], rule)  # queuing twice doesn't duplicate
        new = matchmaking.run(s, TODAY)
        assert len(new) == 2
        low, high = (store.get_pact(s, p) for p in new)
        assert sorted(membership.member_ids(s, low.id)) == sorted(people[:4])
        assert low.ranking_mode == RankingMode.IMPROVEMENT  # tiers 1-2
        assert high.ranking_mode == RankingMode.IMPROVEMENT  # all tier 5
        assert low.mode == PactMode.MATCHED
        assert store.waiting_entries(s) == []
        assert matchmaking.run(s, TODAY) == []  # nobody left


def test_wide_tier_groups_fall_back_to_completion():
    assert matchmaking.ranking_for([1, 1, 4, 4]) == RankingMode.COMPLETION
    assert matchmaking.ranking_for([None, None]) == RankingMode.IMPROVEMENT


def test_too_few_people_keep_waiting():
    with session_scope() as s:
        rule = add_rule(s)
        for i in range(3):
            matchmaking.enqueue(s, add_user(s, f"P{i}"), rule)
        assert matchmaking.run(s, TODAY) == []
        assert len(store.waiting_entries(s)) == 3


# --- lifecycle and settlement ---------------------------------------------------

def _score(s, pact_id, user_id, rank, total, days_met=5, days=7):
    for i in range(days):
        s.add(DailyScore(pact_id=pact_id, user_id=user_id, day=TODAY + timedelta(days=i),
                         raw_value=1.0, progress=1.0 if i < days_met else 0.5, points=1.0))
    s.add(PactStanding(pact_id=pact_id, user_id=user_id, as_of=TODAY + timedelta(days=6),
                       total=total, rank=rank))
    s.flush()


def test_first_place_wins_and_ties_share_it():
    with session_scope() as s:
        ana, bo, cy = add_user(s), add_user(s, "Bo"), add_user(s, "Cy")
        pact = _friends(s, ana, add_rule(s))
        membership.join(s, pact.id, bo)
        membership.join(s, pact.id, cy)
        _score(s, pact.id, ana, rank=1, total=9)
        _score(s, pact.id, bo, rank=1, total=9)
        _score(s, pact.id, cy, rank=3, total=4, days_met=2)

        after_end = pact.end_date + timedelta(days=1)
        lifecycle.start_if_due(s, pact, pact.start_date)
        assert lifecycle.advance(s, after_end)["ended"] == [pact.id]
        result = settlement.settle(s, pact.id)  # second call: no duplicate grants
        assert sorted(result["winners"]) == sorted([ana, bo])
        assert result["places"][cy] == 3
        assert result["team_won"] is True  # 2 of 3 met the goal
        assert len(store.grants_for_pact(s, pact.id)) == 2


def test_members_who_left_are_not_placed():
    with session_scope() as s:
        ana, bo = add_user(s), add_user(s, "Bo")
        pact = _friends(s, ana, add_rule(s))
        membership.join(s, pact.id, bo)
        _score(s, pact.id, ana, rank=2, total=5)
        _score(s, pact.id, bo, rank=1, total=9)
        membership.leave(s, pact.id, bo)
        assert settlement.places(s, pact.id) == {ana: 1}


def test_solo_member_wins_only_by_meeting_the_goal():
    with session_scope() as s:
        rule = add_rule(s)
        ana, bo = add_user(s), add_user(s, "Bo")
        done, short = _solo(s, ana, rule), _solo(s, bo, rule)
        assert done.ranking_mode == RankingMode.COMPLETION  # solo is always completion
        _score(s, done.id, ana, rank=1, total=1.0, days_met=5)
        _score(s, short.id, bo, rank=1, total=0.4, days_met=2)
        assert lifecycle.end_now(s, done.id)["winners"] == [ana]
        assert lifecycle.end_now(s, short.id)["winners"] == []


def test_a_long_solo_pact_is_not_won_after_one_good_week():
    """Jay's review: 5 good days used to win a 4-week "5 of 7 days" solo pact."""
    with session_scope() as s:
        ana = add_user(s)
        pact = creation.create_pact(s, ana, add_rule(s), PactMode.SOLO, today=TODAY,
                                    period_days=28)
        membership.join(s, pact.id, ana)
        # The scoring engine scales "days required" to 28 days: 5 good days is about 25%.
        _score(s, pact.id, ana, rank=1, total=0.25, days_met=5, days=28)
        assert lifecycle.end_now(s, pact.id)["winners"] == []


def test_days_needed_scale_with_the_pact_length_and_rest_days():
    with session_scope() as s:
        ana = add_user(s)
        week = _friends(s, ana, add_rule(s))
        month = creation.create_pact(s, ana, add_rule(s, "Walk more"), PactMode.FRIENDS,
                                     today=TODAY, period_days=28)
        assert settlement.days_needed(week, None) == 5
        assert settlement.days_needed(month, None) == 20
        assert settlement.days_needed(month, None, excused=7) == 15


def test_group_members_meet_the_goal_only_over_the_whole_pact():
    with session_scope() as s:
        ana, bo = add_user(s), add_user(s, "Bo")
        pact = creation.create_pact(s, ana, add_rule(s), PactMode.FRIENDS, today=TODAY,
                                    period_days=28, ranking_mode=RankingMode.IMPROVEMENT)
        membership.join(s, pact.id, ana)
        membership.join(s, pact.id, bo)
        _score(s, pact.id, ana, rank=1, total=1.5, days_met=20, days=28)
        _score(s, pact.id, bo, rank=2, total=0.5, days_met=5, days=28)
        result = lifecycle.end_now(s, pact.id)
        assert result["winners"] == [ana]
        assert result["met_goal"] == [ana]


def test_no_scores_means_no_winner():
    with session_scope() as s:
        ana = add_user(s)
        pact = _solo(s, ana, add_rule(s))
        result = lifecycle.end_now(s, pact.id)
        assert result["winners"] == [] and result["places"] == {ana: None}


def test_settling_an_active_pact_is_refused():
    with session_scope() as s:
        pact = _solo(s, add_user(s), add_rule(s))
        with pytest.raises(PactError):
            settlement.settle(s, pact.id)
