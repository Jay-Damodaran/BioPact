"""Sponsor coupons (written by coupon_catalog) and friend-defined rewards
(written by user_defined_rewards). Both owned by Bilal. Sponsors never see health data.
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from DB.common import utc_now


class Coupon(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    sponsor: str
    title: str
    description: str = ""
    goal_tags: str = ""  # comma-separated, e.g. "sleep,recovery"
    active: bool = True
    created_at: datetime = Field(default_factory=utc_now)


class FriendReward(SQLModel, table=True):
    """A reward a friend group sets for its own pact, e.g. "loser buys lunch". Never cash."""

    id: Optional[int] = Field(default=None, primary_key=True)
    description: str
    created_by: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=utc_now)
