"""Friend groups set their own reward for first place, like "winner picks the restaurant".

Team decisions (DECISIONS.md): the reward goes to first place (rank 1 in the scoring
engine's PactStanding; ties share it), and the pact creator picks the pact's reward: a
sponsor coupon or a friend reward. So a friend reward is one line of text that the creator
writes before creating the pact; pact creation stores its id as `Pact.reward_friend_id`.

Public functions:
    add_reward(created_by, text)           write a reward (checked: no money, nothing harmful)
    get_reward(reward_id)                  one reward; pact creation calls it to check the choice
    my_rewards(user_id)                    rewards someone wrote, to pick from
    remove(reward_id, user_id)             only its author, and only while no pact uses it
    resolve(pact_id, standings, session)   settlement: who receives the pact's friend reward

Rules (from the research: keep stakes playful, never money, no last-place shaming):
never cash or anything that reads like a bet; nothing harmful (no drinking dares, no
fasting, no "skip sleep").
"""
import re
from typing import Dict, List, Optional, Union

from pydantic import BaseModel
from sqlmodel import Session, select

from DB.coupons_DB.models import FriendReward
from DB.pacts_DB.models import Pact
from user_defined_rewards.store import get_engine

TEXT_LENGTH = (3, 120)

_MONEY = re.compile(
    r"([$€£¥]|\b\d+\s*(bucks?|dollars?|usd|euros?|pounds?)\b|\b(cash|money|venmo|paypal|zelle|cash ?app|"
    r"bets?|betting|wager\w*|gambl\w*|pay (me|us|you|them)|owes? \w+ \d+)\b)", re.I)
_HARMFUL = re.compile(
    r"\b((do|take|takes) (a |\d+ )?shots?|shots? of|chug\w*|drunk|beers?|alcohol|vodka|tequila|fasting|starv\w*|"
    r"skip (a )?meals?|no sleep|all[- ]?nighters?|vap(e|ing)|smok\w*)\b", re.I)


class RewardError(Exception):
    pass


class MemberStanding(BaseModel):
    """One member's final standing, built by pact_services.settlement from PactStanding."""

    user_id: int
    place: Optional[int]  # 1 = first place (ties share it); None = not placed
    beat_normal: bool = False  # accepted, not used: friend rewards go to first place only
    team_won: bool = False  # accepted, not used


class RewardOutcome(BaseModel):
    reward_id: int
    kind: str = "reward"
    text: str
    created_by: int
    recipients: List[int]  # the pact's first place (ties share it)


def validate_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    lo, hi = TEXT_LENGTH
    if not lo <= len(cleaned) <= hi:
        raise RewardError(f"Keep it between {lo} and {hi} characters.")
    if _MONEY.search(cleaned):
        raise RewardError("Keep it friendly: no money or bets. Try something like \"winner picks the restaurant\".")
    if _HARMFUL.search(cleaned):
        raise RewardError("Pick something that's fun and healthy for everyone.")
    return cleaned


def _view(reward: FriendReward) -> Dict:
    return {"id": reward.id, "text": reward.description, "created_by": reward.created_by,
            "created_at": reward.created_at.isoformat()}


def add_reward(created_by: int, text: str) -> Dict:
    reward = FriendReward(description=validate_text(text), created_by=int(created_by))
    with Session(get_engine()) as s:
        s.add(reward)
        s.commit()
        s.refresh(reward)
        return _view(reward)


def get_reward(reward_id: int) -> Dict:
    """Raises RewardError if there is no such reward (pact creation shows the message)."""
    with Session(get_engine()) as s:
        reward = s.get(FriendReward, reward_id)
        if reward is None:
            raise RewardError("That reward doesn't exist any more. Write a new one.")
        return _view(reward)


def my_rewards(user_id: int) -> List[Dict]:
    user_id = int(user_id)  # main.py may pass our User.id as text
    with Session(get_engine()) as s:
        rows = s.exec(select(FriendReward).where(FriendReward.created_by == user_id)
                      .order_by(FriendReward.id.desc())).all()
        return [_view(r) for r in rows]


def remove(reward_id: int, user_id: int) -> None:
    user_id = int(user_id)
    with Session(get_engine()) as s:
        reward = s.get(FriendReward, reward_id)
        if reward is None:
            raise RewardError("No such reward.")
        if reward.created_by != user_id:
            raise RewardError("Only the person who wrote it can remove it.")
        if s.exec(select(Pact.id).where(Pact.reward_friend_id == reward_id)).first() is not None:
            raise RewardError("A pact already uses this reward, so it can't be removed.")
        s.delete(reward)
        s.commit()


def resolve(pact_id: Union[int, str], standings: List[MemberStanding],
            session: Optional[Session] = None) -> List[RewardOutcome]:
    """Who receives the pact's friend reward (Pact.reward_friend_id): everyone in first place.
    Empty when the pact's reward isn't a friend reward. Read-only; settlement can pass its
    own session so the read happens inside its transaction."""
    if session is not None:
        return _resolve(session, int(pact_id), standings)
    with Session(get_engine()) as s:
        return _resolve(s, int(pact_id), standings)


def _resolve(s: Session, pact_id: int, standings: List[MemberStanding]) -> List[RewardOutcome]:
    pact = s.get(Pact, pact_id)
    reward = s.get(FriendReward, pact.reward_friend_id) if pact and pact.reward_friend_id else None
    if reward is None:
        return []
    winners = list(dict.fromkeys(m.user_id for m in standings if m.place == 1))
    return [RewardOutcome(reward_id=reward.id, text=reward.description, created_by=reward.created_by,
                          recipients=winners)]
