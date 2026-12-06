"""An in-memory copy of the one database with demo offers, 8 users (ids 1-8) and 6 pacts (ids 1-6).
Coupons point at real users and pacts because the database enforces foreign keys."""
from datetime import date

import pytest
from sqlmodel import Session

from coupon_catalog import service, store
from DB.engine import IN_MEMORY, get_engine
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import Pact, PactMode
from DB.users_DB.models import User


@pytest.fixture(autouse=True)
def coupons_db():
    engine = get_engine(IN_MEMORY)
    store.use_engine(engine)
    service.seed_offers()
    with Session(engine) as s:
        s.add_all([User(display_name=f"Person {i}") for i in range(1, 9)])
        rule = GoalRule(goal_text="g", normalized_text="g", rule_json="{}")
        s.add(rule)
        s.flush()
        s.add_all([Pact(goal_rule_id=rule.id, mode=PactMode.FRIENDS, creator_id=1,
                        start_date=date(2026, 11, 29), end_date=date(2026, 12, 5)) for _ in range(6)])
        s.commit()
    return engine
