import json
from datetime import date, timedelta

import pytest
from sqlmodel import select

from DB.bioprofiles_DB.models import Baseline, DailyMetric, UserTier
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import MemberStatus, Pact, PactMember, PactMode, RankingMode
from DB.scores_DB.models import DailyScore, PactStanding
from DB.users_DB.models import User
from scoring_engine.run import pact_days, score_all, score_pact
from scoring_engine.tiers import assign_tiers, compute_tiers, fitness_scores

START = date(2026, 11, 29)
END = START + timedelta(days=6)
AS_OF = date(2026, 12, 2)  # pact half-way through
SLEEP_RULE = {"metric": "sleep_duration_h", "direction": "at_least", "threshold": 7.5,
              "ranking": {"allowed": ["completion", "improvement"], "default": "completion"}}


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def add_users(session, n):
    users = [User(display_name=f"U{i}", sensorbio_user_id=f"sb{i}") for i in range(n)]
    session.add_all(users)
    session.flush()
    return [u.id for u in users]


def add_metric(session, user_id, metric, values_by_day):
    session.add_all([DailyMetric(user_id=user_id, day=d, metric=metric, value=v)
                     for d, v in values_by_day.items()])


def make_pact(session, user_ids, rule=SLEEP_RULE, ranking_mode=None, left=()):
    goal = GoalRule(goal_text="sleep", normalized_text="sleep", rule_json=json.dumps(rule))
    session.add(goal)
    session.flush()
    pact = Pact(goal_rule_id=goal.id, mode=PactMode.FRIENDS, creator_id=user_ids[0],
                start_date=START, end_date=END, ranking_mode=ranking_mode)
    session.add(pact)
    session.flush()
    session.add_all([PactMember(pact_id=pact.id, user_id=u,
                                status=MemberStatus.LEFT if u in left else MemberStatus.ACTIVE)
                     for u in user_ids])
    return pact.id


def days(start, n):
    return [start + timedelta(days=i) for i in range(n)]


def test_pact_days_stop_at_as_of_and_end():
    assert pact_days(START, END, AS_OF) == days(START, 4)
    assert len(pact_days(START, END, END + timedelta(days=5))) == 7
    assert pact_days(START, END, START - timedelta(days=1)) == []


def test_score_pact_writes_scores_standings_and_baselines(engine):
    with session_scope(engine) as s:
        a, b, gone = add_users(s, 3)
        history = {d: 6.5 for d in days(START - timedelta(days=7), 7)}
        add_metric(s, a, "sleep_duration_h", {**history, **{d: 8.0 for d in days(START, 7)}})
        add_metric(s, b, "sleep_duration_h", {**history, **{d: 6.0 for d in days(START, 7)}})
        pact_id = make_pact(s, [a, b, gone], left=(gone,))

    score_pact(engine, pact_id, AS_OF)
    with session_scope(engine) as s:
        n_scores = len(s.exec(select(DailyScore)).all())
        standings = {r.user_id: (r.rank, r.total, r.as_of) for r in s.exec(select(PactStanding))}
        baselines = {(r.user_id, r.center) for r in s.exec(select(Baseline))}
    assert n_scores == 2 * 4  # 2 active members x 4 days so far; the leaver isn't scored
    assert standings[a] == (1, 1.0, AS_OF)
    assert standings[b][0] == 2 and standings[b][1] == pytest.approx(6 / 7.5)
    assert baselines == {(a, 6.5), (b, 6.5)}


def test_scoring_twice_overwrites_not_duplicates(engine):
    with session_scope(engine) as s:
        (a,) = add_users(s, 1)
        add_metric(s, a, "sleep_duration_h", {d: 8.0 for d in days(START, 7)})
        pact_id = make_pact(s, [a])
    score_pact(engine, pact_id, AS_OF)
    score_pact(engine, pact_id, AS_OF)
    with session_scope(engine) as s:
        assert len(s.exec(select(DailyScore)).all()) == 4


def test_pact_ranking_mode_overrides_rule_default(engine):
    with session_scope(engine) as s:
        a, b = add_users(s, 2)
        add_metric(s, a, "sleep_duration_h", {d: 5.0 for d in days(START - timedelta(days=7), 14)}
                   | {d: 7.0 for d in days(START, 7)})  # big improvement, misses target
        add_metric(s, b, "sleep_duration_h", {d: 8.0 for d in days(START - timedelta(days=7), 14)})
        pact_id = make_pact(s, [a, b], ranking_mode=RankingMode.IMPROVEMENT)
    results = {r.user_id: r for r in score_pact(engine, pact_id, AS_OF)}
    assert results[a].total > results[b].total


def test_score_all_skips_bad_rules_and_future_pacts(engine):
    with session_scope(engine) as s:
        (a,) = add_users(s, 1)
        add_metric(s, a, "sleep_duration_h", {d: 8.0 for d in days(START, 7)})
        make_pact(s, [a])
        make_pact(s, [a], rule={"metric": "not_a_metric"})
    assert score_all(engine, AS_OF) == {"scored": 1, "skipped": 1}
    assert score_all(engine, START - timedelta(days=1)) == {"scored": 0, "skipped": 0}


def test_fitness_scores_and_tiers():
    per_user = {
        1: {"steps": [3000] * 7, "resting_hr": [75] * 7},
        2: {"steps": [9000] * 7, "resting_hr": [60] * 7},
        3: {"steps": [15000] * 7, "resting_hr": [50] * 7},
        4: {"steps": [15000] * 2},  # too few days: no tier
    }
    scores = fitness_scores(per_user)
    assert set(scores) == {1, 2, 3}
    assert scores[1] < scores[2] < scores[3]
    assert assign_tiers(scores, 3) == {1: 1, 2: 2, 3: 3}


def test_assign_tiers_even_split():
    tiers = assign_tiers({u: float(u) for u in range(9)}, 3)
    assert [tiers[u] for u in range(9)] == [1, 1, 1, 2, 2, 2, 3, 3, 3]


def test_compute_tiers_writes_rows(engine):
    with session_scope(engine) as s:
        ids = add_users(s, 3)
        for i, uid in enumerate(ids):
            add_metric(s, uid, "steps", {d: 4000.0 * (i + 1) for d in days(AS_OF - timedelta(days=9), 10)})
    tiers = compute_tiers(engine, AS_OF)
    assert sorted(tiers.values()) == [1, 2, 3]
    with session_scope(engine) as s:
        assert len(s.exec(select(UserTier)).all()) == 3
