"""Who gets a sponsor coupon at the end of a pact. Pure code, no AI, no database.

Team decisions (Jay, 2026-12-05; DECISIONS.md):
  - The reward goes to FIRST PLACE: rank 1 in the scoring engine's PactStanding. Ties share
    first place, and each tied winner gets a coupon. This module never ranks anyone itself.
  - The pact creator picks how first place is decided (Pact.ranking_mode: completion,
    improvement or raw); the scoring engine applies it.
  - The pact creator picks the reward: a specific offer from the catalogue
    (Pact.reward_coupon_id), or none and let it be a surprise picked to fit the goal.
    Pact.reward_is_surprise hides a chosen offer until the winner opens it.

Choices of my own (Bilal), easy to change:
  - A solo pact's only member "wins" if they completed the pact.
  - A winner with fewer than MIN_DAYS_WITH_DATA days of data gets nothing, so a pact where
    nobody wore the band (everyone tied at rank 1) gives out no coupons.

pact_services.settlement builds one PactOutcome per finished pact and calls
coupon_catalog.service.issue_rewards(outcome).
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, model_validator

Category = Literal["sleep", "movement", "recovery", "stress"]

MIN_DAYS_WITH_DATA = 4
REASON = "first place"


class Winner(BaseModel):
    user_id: int  # our User.id
    days_with_data: int  # the member's DailyScore rows with a raw_value


class PactOutcome(BaseModel):
    """One finished pact. Built by pact_services.settlement from Pact and PactStanding."""

    pact_id: int
    category: Category  # the pact rule's category; a surprise reward fits it
    reward_coupon_id: Optional[int] = None  # Pact.reward_coupon_id; None = surprise
    reward_is_surprise: bool = False  # Pact.reward_is_surprise: keep a chosen offer hidden until opened
    winners: List[Winner]  # rank 1 in PactStanding (ties share it); solo: the member if completed
    # Older names, still accepted (pact_services.integrations sends these): offer_id = the
    # chosen offer, reward_choice = "chosen" | "surprise".
    offer_id: Optional[int] = None
    reward_choice: Optional[str] = None

    @model_validator(mode="after")
    def _older_names(self):
        if self.reward_coupon_id is None and self.offer_id is not None and self.reward_choice != "surprise":
            self.reward_coupon_id = self.offer_id
        return self


def eligible(outcome: PactOutcome) -> List[int]:
    seen = set()
    out = []
    for w in outcome.winners:
        if w.days_with_data >= MIN_DAYS_WITH_DATA and w.user_id not in seen:
            seen.add(w.user_id)
            out.append(w.user_id)
    return out
