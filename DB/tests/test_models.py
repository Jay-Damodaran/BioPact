from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from DB.bioprofiles_DB.models import Baseline, DailyMetric
from DB.engine import IN_MEMORY, get_engine, init_db, session_scope
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import Pact, PactMember, PactMode, PactStatus, RankingMode
from DB.scores_DB.models import DailyScore
from DB.users_DB.models import User

EXPECTED_TABLES = {
    "user", "consent", "dailymetric", "baseline", "usertier", "goalrule", "pact",
    "pactmember", "invite", "matchqueueentry", "rewardgrant", "coupon",
    "friendreward", "dailyscore", "pactstanding", "report", "flag",
}


@pytest.fixture
def engine():
    eng = get_engine(IN_MEMORY)
    init_db(eng)
    return eng


def _user(session, name="Ana", sb_id="sb-1") -> User:
    user = User(display_name=name, sensorbio_user_id=sb_id)
    session.add(user)
    session.flush()
    return user


def _pact(session, creator: User) -> Pact:
    rule = GoalRule(goal_text="Sleep 8h", normalized_text="sleep 8h", rule_json="{}")
    session.add(rule)
    session.flush()
    today = date(2026, 12, 1)
    pact = Pact(goal_rule_id=rule.id, mode=PactMode.FRIENDS, creator_id=creator.id,
                start_date=today, end_date=today + timedelta(days=7))
    session.add(pact)
    session.flush()
    return pact


def test_all_tables_created(engine):
    assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())


def test_init_db_is_idempotent(engine):
    init_db(engine)  # second call must not fail


def test_file_database_created(tmp_path):
    db_file = tmp_path / "sub" / "test.db"
    init_db(get_engine(db_file))
    assert db_file.exists()


def test_daily_metric_round_trip(engine):
    with session_scope(engine) as s:
        user = _user(s)
        s.add(DailyMetric(user_id=user.id, day=date(2026, 12, 1), metric="steps", value=8000))
    with session_scope(engine) as s:
        row = s.exec(select(DailyMetric)).one()
        assert (row.metric, row.value, row.source) == ("steps", 8000, "sensorbio")


def test_daily_metric_unique_per_user_day_metric(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as s:
            user = _user(s)
            for _ in range(2):
                s.add(DailyMetric(user_id=user.id, day=date(2026, 12, 1), metric="steps", value=1))


def test_foreign_keys_enforced(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as s:
            s.add(Baseline(user_id=999, metric="steps", as_of=date(2026, 12, 1),
                           center=1, spread=1, n_days=7))


def test_sensorbio_id_unique(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as s:
            _user(s, "A", "sb-same")
            _user(s, "B", "sb-same")


def test_session_scope_rolls_back_on_error(engine):
    with pytest.raises(RuntimeError):
        with session_scope(engine) as s:
            _user(s)
            raise RuntimeError("boom")
    with session_scope(engine) as s:
        assert s.exec(select(User)).all() == []


def test_pact_member_and_score(engine):
    with session_scope(engine) as s:
        ana = _user(s)
        pact = _pact(s, ana)
        s.add(PactMember(pact_id=pact.id, user_id=ana.id))
        s.add(DailyScore(pact_id=pact.id, user_id=ana.id, day=date(2026, 12, 2),
                         raw_value=7.5, progress=0.9, points=0.9))
    with session_scope(engine) as s:
        pact = s.exec(select(Pact)).one()
        assert pact.status == PactStatus.OPEN and pact.mode == PactMode.FRIENDS
        assert s.exec(select(DailyScore)).one().points == pytest.approx(0.9)


def test_pact_ranking_mode_defaults_to_rule_and_can_be_set(engine):
    with session_scope(engine) as s:
        ana = _user(s)
        pact = _pact(s, ana)
        assert pact.ranking_mode is None  # None = use the rule's default
        pact.ranking_mode = RankingMode.IMPROVEMENT
    with session_scope(engine) as s:
        assert s.exec(select(Pact)).one().ranking_mode == RankingMode.IMPROVEMENT


def test_created_at_is_utc(engine):
    with session_scope(engine) as s:
        user = _user(s)
        assert user.created_at.tzinfo == timezone.utc
        assert datetime.now(timezone.utc) - user.created_at < timedelta(seconds=5)


def test_file_database_uses_wal_and_waits_when_busy(tmp_path):
    from sqlalchemy import text

    from DB.engine import BUSY_TIMEOUT_MS
    engine = get_engine(tmp_path / "t.db")
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == BUSY_TIMEOUT_MS
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
