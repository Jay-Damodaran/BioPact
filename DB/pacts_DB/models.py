"""Pacts, members, invites, the match queue and reward grants.

Written only by pact_services/store.py (Reyan). Read by scoring_engine, messaging, app.
"""
from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint

from DB.common import utc_now


class PactMode(str, Enum):
    SOLO = "solo"
    FRIENDS = "friends"
    MATCHED = "matched"


class PactStatus(str, Enum):
    OPEN = "open"
    ACTIVE = "active"
    ENDED = "ended"


class MemberStatus(str, Enum):
    ACTIVE = "active"
    LEFT = "left"
    REMOVED = "removed"  # e.g. by fair_play through membership


class RankingMode(str, Enum):
    """How members are ranked. 1st place gets the pact's reward."""

    RAW = "raw"  # raw performance (e.g. hours slept)
    IMPROVEMENT = "improvement"  # change vs the person's own baseline
    COMPLETION = "completion"  # % of the personal or pact target reached


class Pact(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_rule_id: int = Field(foreign_key="goalrule.id", index=True)
    mode: PactMode
    # Chosen by the creator from the modes the rule allows; None = the rule's default.
    # Matched pacts: set by matchmaking (no creator choice).
    ranking_mode: Optional[RankingMode] = None
    status: PactStatus = PactStatus.OPEN
    creator_id: int = Field(foreign_key="user.id")
    start_date: date
    end_date: date
    max_members: int = 6
    # Reward for 1st place, chosen by the creator. Hidden until the pact ends if surprise.
    reward_coupon_id: Optional[int] = Field(default=None, foreign_key="coupon.id")
    reward_friend_id: Optional[int] = Field(default=None, foreign_key="friendreward.id")
    reward_is_surprise: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class PactMember(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("pact_id", "user_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    status: MemberStatus = MemberStatus.ACTIVE
    target_value: Optional[float] = None  # personal target, if the rule allows one
    joined_at: datetime = Field(default_factory=utc_now)


class Invite(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    created_by: int = Field(foreign_key="user.id")
    expires_at: datetime
    used_by: Optional[int] = Field(default=None, foreign_key="user.id")


class MatchQueueEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    goal_rule_id: int = Field(foreign_key="goalrule.id", index=True)
    tier: Optional[int] = None  # snapshot from UserTier at enqueue time
    matched_pact_id: Optional[int] = Field(default=None, foreign_key="pact.id")
    enqueued_at: datetime = Field(default_factory=utc_now)


class RewardGrant(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    pact_id: int = Field(foreign_key="pact.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    coupon_id: Optional[int] = Field(default=None, foreign_key="coupon.id")
    friend_reward_id: Optional[int] = Field(default=None, foreign_key="friendreward.id")
    granted_at: datetime = Field(default_factory=utc_now)
