"""Database access for friend-defined rewards.

The table is Jay's `FriendReward` model (`DB/coupons_DB/models.py`) in the one database file;
`Pact.reward_friend_id` points to it. user_defined_rewards is its only writer.
"""
from typing import Optional

from sqlalchemy.engine import Engine

from DB.engine import get_engine as database_engine
from DB.engine import init_db

_engine: Optional[Engine] = None


def get_engine() -> Engine:
    if _engine is None:
        use_engine(database_engine())
    return _engine


def use_engine(engine: Engine) -> None:
    """Point this module at a database (tests pass an in-memory one) and create missing tables."""
    global _engine
    _engine = engine
    init_db(engine)
