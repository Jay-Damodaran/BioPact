"""Daily scores and pact standings. Written by scoring_engine only.

Read by pact_services.settlement (1st place gets the reward) and the app (leaderboards).
`raw_value` is private: the app must only show `progress`, `points` and `rank` to
other members unless the person's consent allows raw values.
"""
from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint

from DB.common import utc_now


class DailyScore(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("pact_id", "user_id", "day"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    day: date
    raw_value: Optional[float] = None  # None when no data that day
    progress: float = 0.0  # meaning depends on ranking mode (fraction, improvement...)
    points: float = 0.0  # what the ranking sums, after caps
    excused: bool = False  # low-recovery rest day, left out of the target
    capped: bool = False  # score cap or load cap applied
    computed_at: datetime = Field(default_factory=utc_now)


class PactStanding(SQLModel, table=True):
    """Ranking of each member in a pact, as of a day. Rank 1 = first place."""

    __table_args__ = (UniqueConstraint("pact_id", "user_id", "as_of"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    as_of: date
    total: float
    rank: int
    computed_at: datetime = Field(default_factory=utc_now)
