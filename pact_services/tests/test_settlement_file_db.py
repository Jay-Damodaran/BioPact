"""Settlement on a real database FILE, with a stand-in for Bilal's coupon_catalog.

In-memory tests share one connection, so they can't see SQLite's file lock. On a file,
any write on a second connection while settlement's transaction is open waits and fails
with "database is locked". Settlement must hand its own session to other modules.
"""
import sys
import types
from datetime import timedelta

from sqlalchemy import create_engine, text
from sqlmodel import Session

from DB.engine import get_engine
from DB.pacts_DB.models import PactMode
from DB.scores_DB.models import DailyScore, PactStanding
from login_consent import db
from login_consent.db import session_scope
from pact_services import creation, lifecycle, membership
from pact_services.tests.helpers import TODAY, add_rule, add_user, rule_json


def _fake_coupon_catalog(monkeypatch, path):
    """issue_rewards that writes like Bilal's: in the caller's session, else its own connection."""
    issued = []

    def issue_rewards(outcome, session=None):
        insert = text("INSERT INTO fake_issued (pact_id) VALUES (:p)")
        if session is not None:
            session.exec(insert, params={"p": outcome.pact_id})
        else:  # a second connection: blocks on settlement's open write transaction
            other = create_engine(f"sqlite:///{path}", connect_args={"timeout": 0.5})
            with Session(other) as s:
                s.exec(insert, params={"p": outcome.pact_id})
                s.commit()
        issued.append(outcome.pact_id)
        return [{"pact_id": outcome.pact_id}]

    rules = types.ModuleType("coupon_catalog.reward_rules")
    rules.PactOutcome = lambda **kw: types.SimpleNamespace(**kw)
    rules.Winner = lambda **kw: types.SimpleNamespace(**kw)
    service = types.ModuleType("coupon_catalog.service")
    service.issue_rewards = issue_rewards
    package = types.ModuleType("coupon_catalog")
    for name, mod in (("coupon_catalog", package), ("coupon_catalog.reward_rules", rules),
                      ("coupon_catalog.service", service)):
        monkeypatch.setitem(sys.modules, name, mod)
    return issued


def test_settling_with_a_coupon_reward_does_not_lock_the_database(tmp_path, monkeypatch):
    path = tmp_path / "biopact.db"
    db.use_engine(get_engine(path))
    with session_scope() as s:
        s.exec(text("CREATE TABLE fake_issued (pact_id TEXT)"))
        ana, bo = add_user(s, "Ana"), add_user(s, "Bo")
        pact = creation.create_pact(s, ana, add_rule(s, rule=rule_json()), PactMode.FRIENDS,
                                    today=TODAY, start_date=TODAY)
        membership.join(s, pact.id, ana)
        membership.join(s, pact.id, bo)
        for user, total, rank in ((ana, 9.0, 1), (bo, 3.0, 2)):
            for d in range(7):
                s.add(DailyScore(pact_id=pact.id, user_id=user, day=TODAY + timedelta(days=d),
                                 raw_value=1.0, progress=1.0, points=total))
            s.add(PactStanding(pact_id=pact.id, user_id=user, as_of=TODAY + timedelta(days=6),
                               total=total, rank=rank))
        pact_id = pact.id

    issued = _fake_coupon_catalog(monkeypatch, path)
    with session_scope() as s:
        result = lifecycle.end_now(s, pact_id)  # raised "database is locked" before the fix
    assert result["winners"] == [ana] and result["coupons_issued"] == 1
    assert issued == [str(pact_id)]
    with session_scope() as s:  # the coupon write was committed with the settlement
        assert s.exec(text("SELECT COUNT(*) FROM fake_issued")).one()[0] == 1
