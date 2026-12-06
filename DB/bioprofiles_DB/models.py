"""Per-user health data.

- DailyMetric: written by data_sync only.
- Baseline, UserTier, TierMove: written by scoring_engine only.

DailyMetric is "long" format (one row per user, day and metric) so any metric the
goal compiler picks can be stored without a schema change.
"""
from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint

from DB.common import utc_now


class DailyMetric(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("user_id", "day", "metric"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    day: date = Field(index=True)  # local day in configs.TIMEZONE
    metric: str = Field(index=True)  # catalogue name, e.g. "steps", "sleep_duration_min"
    value: float
    source: str = "sensorbio"  # "sensorbio" or "simulated" (demo seed data)
    synced_at: datetime = Field(default_factory=utc_now)


class Baseline(SQLModel, table=True):
    """A person's normal level for one metric, as of a given day."""

    __table_args__ = (UniqueConstraint("user_id", "metric", "as_of"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    metric: str = Field(index=True)
    as_of: date
    center: float  # robust "normal" (median)
    spread: float  # robust day-to-day variation (scaled MAD)
    n_days: int  # how many days it was built from
    computed_at: datetime = Field(default_factory=utc_now)


class UserTier(SQLModel, table=True):
    """Fitness tier for matchmaking. 1 = lowest. One row per user, domain and day."""

    __table_args__ = (UniqueConstraint("user_id", "domain", "as_of"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    domain: str = "fitness"
    as_of: date
    tier: int
    computed_at: datetime = Field(default_factory=utc_now)


class TierMove(SQLModel, table=True):
    """A promotion (+1) or relegation (-1) after a matched fitness pact. Written by
    scoring_engine only; one row per person and pact, so a pact moves people once."""

    __table_args__ = (UniqueConstraint("user_id", "pact_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    change: int  # +1 promoted, -1 relegated
    from_tier: int
    to_tier: int
    created_at: datetime = Field(default_factory=utc_now)
