"""Who gets a sponsor coupon at the end of a pact. Pure code, no AI, no database.

Team decisions (Jay, 2026-12-05):
  - The coupon goes to FIRST PLACE. Ties share first place, and each tied winner gets one.
  - The pact creator chooses how first place is decided: improvement from their own
    baseline, or raw performance (goal_compiler.rules.ranking_score + places).
  - The pact creator chooses the reward: a surprise (picked from the catalogue to fit the
    goal, hidden until opened) or a specific offer chosen from the catalogue up front.

Choices of my own (Bilal), easy to change:
  - A solo pact's only member "wins" if they completed the pact.
  - A winner with fewer than MIN_DAYS_WITH_DATA days of data gets nothing, so taking the
    band off can never win a coupon.

pact_services.settlement builds one PactOutcome per finished pact and calls
coupon_catalog.service.issue_rewards(outcome).
"""
from typing import List, Literal, Optional

from pydantic import BaseModel

Category = Literal["sleep", "movement", "recovery", "stress"]
RewardChoice = Literal["surprise", "chosen"]

MIN_DAYS_WITH_DATA = 4


class Winner(BaseModel):
    user_id: str
    days_with_data: int  # rules.PeriodResult.days_with_data


class PactOutcome(BaseModel):
    """One finished pact. Built by pact_services.settlement."""

    pact_id: str
    category: Category  # the pact rule's category; a surprise reward fits it
    reward_choice: RewardChoice = "surprise"  # set by the pact creator
    offer_id: Optional[int] = None  # the creator's chosen offer when reward_choice == "chosen"
    winners: List[Winner]  # everyone in first place (rules.places == 1); for solo: the member if completed


def eligible(outcome: PactOutcome) -> List[str]:
    seen = set()
    out = []
    for w in outcome.winners:
        if w.days_with_data >= MIN_DAYS_WITH_DATA and w.user_id not in seen:
            seen.add(w.user_id)
            out.append(w.user_id)
    return out


REASON = "first place"
