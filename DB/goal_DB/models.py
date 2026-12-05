"""Compiled goal rules and the saved-rule cache. Written by goal_compiler (Bilal).

`rule_json` is stored as text and owned by goal_compiler. Other modules must not
parse it directly: scoring_engine reads it only through scoring_engine.rule_adapter.
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from DB.common import utc_now


class GoalRule(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_text: str  # what the user typed
    normalized_text: str = Field(index=True)  # cache lookup key
    rule_json: str  # format owned by goal_compiler
    measurable: bool = True  # False when SensorBio cannot track the goal
    user_approved: Optional[bool] = None  # None = not reviewed yet
    rejection_note: Optional[str] = None  # why a user rejected it
    created_at: datetime = Field(default_factory=utc_now)
