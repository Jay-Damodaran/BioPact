"""Tables for friend-defined rewards. Live in configs.COUPONS_DB_PATH next to the coupon tables.
user_defined_rewards is the only module that writes them."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint, event
from sqlmodel import Field, SQLModel, create_engine

import configs


def now() -> datetime:
    return datetime.now(timezone.utc)


class PactReward(SQLModel, table=True):
    __tablename__ = "pact_user_rewards"

    id: Optional[int] = Field(default=None, primary_key=True)
    pact_id: str = Field(index=True)
    created_by: str
    kind: str  # reward | forfeit
    text: str  # e.g. "Winner gets lunch from the rest of us"
    applies_to: str  # see service.APPLIES_TO
    active: bool = True
    created_at: datetime = Field(default_factory=now)


class PactRewardAcceptance(SQLModel, table=True):
    """Forfeits only bind members who said yes to them."""

    __tablename__ = "pact_user_reward_acceptances"
    __table_args__ = (UniqueConstraint("reward_id", "user_id", name="accept_once"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    reward_id: int = Field(foreign_key="pact_user_rewards.id", index=True)
    user_id: str
    accepted_at: datetime = Field(default_factory=now)


TABLES = [PactReward.__table__, PactRewardAcceptance.__table__]
_engine = None


def _pragmas(dbapi_connection, _record):
    cur = dbapi_connection.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def make_engine(url: Optional[str] = None):
    if url is None:
        configs.COUPONS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{configs.COUPONS_DB_PATH}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _pragmas)
    return engine


def get_engine():
    if _engine is None:
        use_engine(make_engine())
    return _engine


def use_engine(engine) -> None:
    global _engine
    _engine = engine
    SQLModel.metadata.create_all(engine, tables=TABLES)
