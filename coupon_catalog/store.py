"""All reads and writes of sponsor offers and the coupons given out.

Offers are Jay's `Coupon` table (`DB/coupons_DB/models.py`), which `Pact.reward_coupon_id`
points to. `Coupon.goal_tags` holds the goal category the offer fits ("sleep", ... or "any").
Two tables of this module's own add what `Coupon` doesn't have, in the same database file:
  coupon_offer_terms   per offer: the discount text, the code prefix, how many are left, expiry
  coupon_issued        the wallet: one coupon per winner per pact, with its code and whether it
                       has been opened and used
If Jay later adds these columns to `Coupon`, only this file changes.

coupon_catalog is the only module that writes these tables.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlalchemy.engine import Engine
from sqlmodel import Field, SQLModel

from DB.common import utc_now
from DB.coupons_DB.models import Coupon  # noqa: F401 (re-exported for service.py)
from DB.engine import get_engine as database_engine
from DB.engine import init_db


def now() -> datetime:
    return utc_now()


class OfferTerms(SQLModel, table=True):
    __tablename__ = "coupon_offer_terms"

    coupon_id: int = Field(primary_key=True, foreign_key="coupon.id")
    discount_text: str  # e.g. "15% off"
    code_prefix: str  # demo codes look like PREFIX-XXXX-XXXX
    quantity_left: Optional[int] = None  # None = unlimited
    expires_on: Optional[date] = None
    is_demo: bool = True  # demo offer, not a real discount


class IssuedCoupon(SQLModel, table=True):
    __tablename__ = "coupon_issued"
    __table_args__ = (UniqueConstraint("user_id", "pact_id", name="one_coupon_per_member_per_pact"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    coupon_id: int = Field(foreign_key="coupon.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    reward_type: str  # surprise | chosen
    reason: str  # why it was given ("first place"), kept for fair_play checks
    code: str
    issued_at: datetime = Field(default_factory=now)
    revealed_at: Optional[datetime] = None  # hidden rewards stay closed until opened
    redeemed_at: Optional[datetime] = None


_engine: Optional[Engine] = None


def get_engine() -> Engine:
    if _engine is None:
        use_engine(database_engine())
    return _engine


def use_engine(engine: Engine) -> None:
    """Point this module at a database (tests pass an in-memory one) and create missing tables."""
    global _engine
    _engine = engine
    init_db(engine)  # also creates this module's tables: they are registered on import
