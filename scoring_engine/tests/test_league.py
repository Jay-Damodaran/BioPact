import json
from datetime import date, timedelta

import pytest
from sqlmodel import select

from DB.bioprofiles_DB.models import TierMove, UserTier
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import MemberStatus, Pact, PactMember, PactMode, PactStatus, RankingMode
from DB.scores_DB.models import DailyScore, PactStanding
from DB.users_DB.models import User
from scoring_engine import league
from scoring_engine.tests.helpers import cond, rule
from scoring_engine.tests.test_run_tiers import add_metric
from scoring_engine.tiers import compute_tiers

END = date(2026, 12, 4)
START = END - timedelta(days=6)


def test_moves_first_up_last_down_with_edges():
    tiers = {1: 2, 2: 2, 3: 2, 4: 2}
    assert league.moves({1: 1, 2: 2, 3: 3, 4: 4}, tiers) == {1: 1, 4: -1}
    assert league.moves({1: 1, 2: 1, 3: 3, 4: 3}, tiers) == {1: 1, 2: 1, 3: -1, 4: -1}  # ties move together
    assert league.moves({1: 1, 2: 2}, {1: 2, 2: 2}) == {1: 1}  # two people: nobody relegated
    assert league.moves({1: 1, 2: 2, 3: 3}, {1: 3, 2: 2, 3: 1}) == {}  # already at top / bottom
    assert league.moves({1: 1, 2: 1, 3: 1}, {1: 2, 2: 2, 3: 2}) == {}  # all tied
    assert league.moves({1: 1, 2: 2, 3: 3}, {1: 2, 2: 2}) == {1: 1}  # no tier: not counted


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def _pact(session, users, metric="steps", mode=PactMode.MATCHED, status=PactStatus.ENDED,
          ranks=None, no_data=(), scored_to=END):
    goal = GoalRule(goal_text=metric, normalized_text=metric, rule_json=json.dumps(rule(cond(metric))))
    session.add(goal)
    session.flush()
    pact = Pact(creator_id=users[0], goal_rule_id=goal.id, mode=mode, status=status,
                ranking_mode=RankingMode.COMPLETION, start_date=START, end_date=END)
    session.add(pact)
    session.flush()
    for i, u in enumerate(users):
        session.add(PactMember(pact_id=pact.id, user_id=u, status=MemberStatus.ACTIVE))
        session.add(DailyScore(pact_id=pact.id, user_id=u, day=END, progress=0.5, points=0.5,
                               raw_value=None if u in no_data else 1.0))
        session.add(PactStanding(pact_id=pact.id, user_id=u, as_of=scored_to,
                                 total=1.0 - i / 10, rank=(ranks or {}).get(u, i + 1)))
    session.flush()
    return pact.id


def _setup(engine, n=4, tier=2, **kw):
    with session_scope(engine) as s:
        users = [User(display_name=f"U{i}", sensorbio_user_id=f"sb{i}") for i in range(n)]
        s.add_all(users)
        s.flush()
        ids = [u.id for u in users]
        for u in ids:
            s.add(UserTier(user_id=u, domain="fitness", as_of=START, tier=tier))
        pact_id = _pact(s, ids, **kw)
    return ids, pact_id


def _tiers(engine):
    with session_scope(engine) as s:
        latest = {}
        for row in s.exec(select(UserTier).order_by(UserTier.as_of)):
            latest[row.user_id] = row.tier
        return latest


def test_ended_matched_fitness_pact_moves_people_once(engine):
    ids, pact_id = _setup(engine)
    assert league.apply_league_moves(engine, END) == {"promoted": 1, "relegated": 1}
    assert league.apply_league_moves(engine, END) == {"promoted": 0, "relegated": 0}
    tiers = _tiers(engine)
    assert tiers[ids[0]] == 3 and tiers[ids[-1]] == 1 and tiers[ids[1]] == 2
    with session_scope(engine) as s:
        assert len(s.exec(select(TierMove).where(TierMove.pact_id == pact_id)).all()) == 2


@pytest.mark.parametrize("kw", [
    {"mode": PactMode.FRIENDS},             # only matched pacts
    {"status": PactStatus.ACTIVE},          # only ended pacts
    {"metric": "sleep_duration_min"},       # only fitness goals
    {"scored_to": END - timedelta(days=1)}, # not scored to the last day yet
])
def test_pacts_that_do_not_count(engine, kw):
    _setup(engine, **kw)
    assert league.apply_league_moves(engine, END) == {"promoted": 0, "relegated": 0}


def test_no_data_member_is_ignored(engine):
    with session_scope(engine) as s:
        users = [User(display_name=f"U{i}", sensorbio_user_id=f"sb{i}") for i in range(3)]
        s.add_all(users)
        s.flush()
        ids = [u.id for u in users]
        for u in ids:
            s.add(UserTier(user_id=u, domain="fitness", as_of=START, tier=2))
        _pact(s, ids, no_data={ids[2]})
    assert league.apply_league_moves(engine, END) == {"promoted": 1, "relegated": 0}  # 2 left: no relegation
    assert _tiers(engine)[ids[2]] == 2


def test_data_placement_does_not_undo_a_league_move(engine):
    ids, _ = _setup(engine)
    league.apply_league_moves(engine, END)
    with session_scope(engine) as s:  # by data alone, the promoted person is the least active
        for rank, u in enumerate(ids):
            add_metric(s, u, "steps", {END - timedelta(days=d): 3000.0 + 2000 * rank for d in range(10)})
    placed = compute_tiers(engine, END + timedelta(days=1))
    assert ids[0] not in placed and ids[1] in placed
    assert _tiers(engine)[ids[0]] == 3
