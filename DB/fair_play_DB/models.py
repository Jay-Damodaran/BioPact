"""User reports and automatic flags. Written by fair_play only; read by pact_services.

Never put health values in `reason` or `detail`: these may be shown to moderators
or other members. Name the metric and the kind of anomaly only.
"""
from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from DB.common import utc_now


class Report(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    reporter_id: int = Field(foreign_key="user.id")
    reported_user_id: int = Field(foreign_key="user.id", index=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    reason: str
    resolved: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class Flag(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    pact_id: Optional[int] = Field(default=None, foreign_key="pact.id")
    day: date
    kind: str  # e.g. "spike", "flatline", "impossible_value"
    metric: str
    resolved: bool = False
    created_at: datetime = Field(default_factory=utc_now)
