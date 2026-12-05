"""All reads and writes to coupons_DB: sponsor offers and the coupons given out.

coupon_catalog is the only module that writes these tables. They live in
configs.COUPONS_DB_PATH (shared with user_defined_rewards, which has its own tables).
"""
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint, event
from sqlmodel import Field, SQLModel, create_engine

import configs


def now() -> datetime:
    return datetime.now(timezone.utc)


class Offer(SQLModel, table=True):
    __tablename__ = "coupon_offers"

    id: Optional[int] = Field(default=None, primary_key=True)
    sponsor: str = Field(index=True)
    title: str
    description: str
    category: str  # sleep | movement | recovery | stress | any
    reward_types: str = "any"  # comma-separated reward types, or "any"
    discount_text: str  # e.g. "15% off"
    code_prefix: str  # demo codes look like PREFIX-XXXX-XXXX
    quantity_left: Optional[int] = None  # None = unlimited
    expires_on: Optional[date] = None
    is_demo: bool = True  # demo offer, not a real discount
    active: bool = True


class IssuedCoupon(SQLModel, table=True):
    __tablename__ = "coupon_issued"
    __table_args__ = (UniqueConstraint("user_id", "pact_id", name="one_coupon_per_member_per_pact"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    offer_id: int = Field(foreign_key="coupon_offers.id", index=True)
    user_id: str = Field(index=True)
    pact_id: str = Field(index=True)
    reward_type: str  # promotion | beat_normal | completion | comeback
    reason: str  # why it was given, kept for fair_play checks
    code: str
    issued_at: datetime = Field(default_factory=now)
    revealed_at: Optional[datetime] = None  # surprise: hidden until the member opens it
    redeemed_at: Optional[datetime] = None


TABLES = [Offer.__table__, IssuedCoupon.__table__]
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
    """Point this module at a database (tests pass an in-memory one) and create its tables."""
    global _engine
    _engine = engine
    SQLModel.metadata.create_all(engine, tables=TABLES)
