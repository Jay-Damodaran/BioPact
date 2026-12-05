"""Who earns a sponsor reward at the end of a pact. Pure code, no AI, no database.

Design (from the team notes and research):
  - Rewards go to everyone who earns them, not just 1st place, so they don't keep
    rewarding the same fit people.
  - At most one reward per person per pact.
  - Comebacks count: returning after a missed day is rewarded, not punished.
  - Rewards are surprises revealed after the debrief, not prizes people play for.

pact_services.settlement builds one MemberResult per member and calls
coupon_catalog.service.issue_reward(result).
"""
from typing import Literal, Optional

from pydantic import BaseModel

RewardType = Literal["promotion", "beat_normal", "completion", "comeback"]
Category = Literal["sleep", "movement", "recovery", "stress"]

MIN_DAYS_WITH_DATA = 4  # too little data -> no reward (also makes skipping the band pointless)

# Best first: a member who qualifies for several gets the first one in this list.
PRIORITY = ("promotion", "beat_normal", "completion", "comeback")


class MemberResult(BaseModel):
    """One member's end-of-pact result. Built by pact_services.settlement."""

    user_id: str
    pact_id: str
    category: Category  # the pact rule's category, used to pick a fitting offer
    completed: bool  # rules.PeriodResult.completed
    beat_normal: bool  # beat their own baseline over the pact (scoring_engine decides)
    comeback_days: int  # rules.PeriodResult.comeback_days
    days_with_data: int  # rules.PeriodResult.days_with_data
    promoted: bool = False  # moved up a tier (matched pacts only)


def earned_reward(result: MemberResult) -> Optional[str]:
    if result.days_with_data < MIN_DAYS_WITH_DATA:
        return None
    earned = {
        "promotion": result.promoted,
        "beat_normal": result.beat_normal,
        "completion": result.completed,
        "comeback": result.comeback_days > 0,
    }
    for reward_type in PRIORITY:
        if earned[reward_type]:
            return reward_type
    return None


REASONS = {
    "promotion": "moved up a tier",
    "beat_normal": "beat their own normal",
    "completion": "completed the pact",
    "comeback": "came back after a missed day",
}
