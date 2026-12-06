"""Head-to-head pacts: ranked by real numbers, e.g. who runs the most miles this week."""
from datetime import timedelta

import pytest

from DB.bioprofiles_DB.models import UserTier
from DB.pacts_DB.models import PactMode, RankingMode
from DB.scores_DB.models import DailyScore
from login_consent.db import session_scope
from pact_services import creation, integrations, invites, matchmaking, membership, routes
from pact_services.errors import PactError
from pact_services.tests.helpers import TODAY, add_rule, add_user, rule_json


def _race(s, creator, rule, share=True):
    pact = creation.create_pact(s, creator, rule, PactMode.FRIENDS, today=TODAY,
                                ranking_mode=RankingMode.RAW, max_members=4)
    membership.join(s, pact.id, creator, share_numbers=share)
    return pact


def test_rule_info_reads_the_metric_through_the_scoring_engine():
    with session_scope() as s:
        info = integrations.get_rule_info(s, add_rule(s, rule=rule_json()))
        assert (info.metric, info.unit_label, info.private) == ("step_distance_mi", "mi", False)
        # A rule the scoring engine can't read is still usable; it just has no metric.
        assert integrations.get_rule_info(s, add_rule(s, rule="{}")).metric is None


def test_joining_a_race_means_agreeing_to_share_your_totals():
    with session_scope() as s:
        ana, ben = add_user(s, "Ana"), add_user(s, "Ben")
        rule = add_rule(s, rule=rule_json())
        with pytest.raises(PactError) as e:
            _race(s, ana, rule, share=False)
        assert e.value.status_code == 403

        pact = _race(s, ana, rule)
        code = invites.create(s, pact.id, ana).code
        with pytest.raises(PactError):
            invites.accept(s, code, ben)
        invites.accept(s, code, ben, share_numbers=True)
        assert set(membership.member_ids(s, pact.id)) == {ana, ben}


def test_solo_and_normal_pacts_need_no_sharing():
    with session_scope() as s:
        ana, rule = add_user(s), add_rule(s, rule=rule_json())
        solo = creation.create_pact(s, ana, rule, PactMode.SOLO, today=TODAY,
                                    ranking_mode=RankingMode.RAW)
        membership.join(s, solo.id, ana)
        friends = creation.create_pact(s, ana, rule, PactMode.FRIENDS, today=TODAY)
        membership.join(s, friends.id, ana)


def test_private_metrics_can_never_be_a_race():
    with session_scope() as s:
        ana = add_user(s)
        hrv = add_rule(s, rule=rule_json("resting_hrv_ms", target_kind="percent_of_baseline",
                                         target=100))
        with pytest.raises(PactError):
            creation.create_pact(s, ana, hrv, PactMode.FRIENDS, today=TODAY,
                                 ranking_mode=RankingMode.RAW)


def _score(s, pact_id, user_id, day, miles, excused=False):
    s.add(DailyScore(pact_id=pact_id, user_id=user_id, day=day, raw_value=miles,
                     points=miles if miles is not None else 0.0, excused=excused))
    s.flush()


def test_leaderboard_shows_miles_so_far():
    with session_scope() as s:
        ana, ben = add_user(s, "Ana"), add_user(s, "Ben")
        pact = _race(s, ana, add_rule(s, rule=rule_json()))
        membership.join(s, pact.id, ben, share_numbers=True)
        day1, day2 = pact.start_date, pact.start_date + timedelta(days=1)
        _score(s, pact.id, ana, day1, 3.0)
        _score(s, pact.id, ana, day2, 4.5)
        _score(s, pact.id, ben, day1, None)  # no data: not counted
        _score(s, pact.id, ben, day2, 2.0)

        view = routes._pact_view(s, pact, ana)
        assert view["shows_numbers"] and view["unit"] == "mi"
        totals = {m["user_id"]: m["total"] for m in view["members"]}
        assert totals == {ana: 7.5, ben: 2.0}


def test_normal_pacts_never_show_totals():
    with session_scope() as s:
        ana = add_user(s)
        pact = creation.create_pact(s, ana, add_rule(s, rule=rule_json()), PactMode.FRIENDS,
                                    today=TODAY, ranking_mode=RankingMode.IMPROVEMENT)
        membership.join(s, pact.id, ana)
        _score(s, pact.id, ana, pact.start_date, 3.0)
        view = routes._pact_view(s, pact, ana)
        assert not view["shows_numbers"] and view["unit"] is None
        assert view["members"][0]["total"] is None


def test_ranking_for_matched_groups():
    top = integrations.TOP_TIER
    assert matchmaking.ranking_for([top] * 4, True, True) == RankingMode.RAW
    assert matchmaking.ranking_for([top] * 4, False, True) == RankingMode.IMPROVEMENT  # not sharing
    assert matchmaking.ranking_for([top] * 4, True, False) == RankingMode.IMPROVEMENT  # private goal
    assert matchmaking.ranking_for([top, top, top, None], True, True) == RankingMode.IMPROVEMENT
    assert matchmaking.ranking_for([1, 1, 1, 1], True, True) == RankingMode.IMPROVEMENT


def _queue(s, rule, tier, share, n=4):
    for i in range(n):
        uid = add_user(s, f"P{tier}{i}", share_raw=share)
        s.add(UserTier(user_id=uid, as_of=TODAY, tier=tier))
        s.flush()
        matchmaking.enqueue(s, uid, rule)


def test_top_athletes_who_share_get_a_straight_race():
    with session_scope() as s:
        rule = add_rule(s, rule=rule_json())
        _queue(s, rule, integrations.TOP_TIER, share=True)
        [pact_id] = matchmaking.run(s, TODAY)
        pact = creation.store.get_pact(s, pact_id)
        assert pact.ranking_mode == RankingMode.RAW
        assert len(membership.member_ids(s, pact_id)) == 4


def test_beginners_compete_on_improvement():
    with session_scope() as s:
        rule = add_rule(s, rule=rule_json())
        _queue(s, rule, 1, share=True)
        [pact_id] = matchmaking.run(s, TODAY)
        assert creation.store.get_pact(s, pact_id).ranking_mode == RankingMode.IMPROVEMENT


def test_won_rewards_show_the_sponsor_offer():
    from DB.coupons_DB.models import Coupon
    with session_scope() as s:
        s.add(Coupon(id=1, sponsor="Nike", title="20% off running shoes")); s.flush()
        ana = add_user(s)
        pact = creation.create_pact(s, ana, add_rule(s, rule=rule_json()), PactMode.SOLO,
                                    today=TODAY, reward_coupon_id=1)
        membership.join(s, pact.id, ana)
        view = routes._pact_view(s, pact, ana)
        assert view["reward"]["offer"]["sponsor"] == "Nike"
        assert integrations.offer_details(s, None) is None and integrations.offer_details(s, 99) is None
