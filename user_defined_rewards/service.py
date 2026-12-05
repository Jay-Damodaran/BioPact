"""Friend groups add their own rewards to a pact, like "winner gets lunch".

Public functions:
    add_reward(pact_id, created_by, kind, text, applies_to)
    list_rewards(pact_id)
    accept(reward_id, user_id)          opt in to a forfeit
    remove(reward_id, user_id)          only the person who added it
    resolve(pact_id, standings)         called by pact_services.settlement at the end

Rules (from the research: keep stakes playful and opt-in, never money, no last-place shaming):
  - Never cash or anything that reads like a bet; nothing harmful (no drinking dares,
    no fasting, no "skip sleep").
  - "reward" = something someone gives. It applies to the top finisher (by percent of
    their own goal, so it's fair), everyone who beat their normal, or the whole group
    if the team wins.
  - "forfeit" = a playful dare ("pick the playlist"). It applies only to members who
    missed their normal AND opted in to that forfeit. There is no "last place" option.
  - At most 3 per pact.
"""
import re
from typing import Callable, Dict, List, Literal, Optional

from pydantic import BaseModel
from sqlmodel import Session, select

from user_defined_rewards.store import PactReward, PactRewardAcceptance, get_engine

Kind = Literal["reward", "forfeit"]
APPLIES_TO = {
    "reward": ("top_finisher", "everyone_who_beat_their_normal", "whole_group_if_team_wins"),
    "forfeit": ("everyone_who_missed",),
}
MAX_PER_PACT = 3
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
    """One member's end-of-pact standing. Built by pact_services.settlement."""

    user_id: str
    completion_pct: float  # rules.PeriodResult.completion_pct (0..1): percent of their own goal
    beat_normal: bool
    team_won: bool


class RewardOutcome(BaseModel):
    reward_id: int
    kind: str
    text: str
    created_by: str
    recipients: List[str]  # reward: who receives it. forfeit: who does it.


def _membership_checker() -> Optional[Callable[[str, str], bool]]:
    """Reyan's pact_services.membership.is_member(pact_id, user_id), once it exists."""
    try:
        from pact_services import membership
        return getattr(membership, "is_member", None)
    except ImportError:
        return None


def _require_member(pact_id: str, user_id: str) -> None:
    check = _membership_checker()
    if check is not None and not check(pact_id, user_id):
        raise RewardError("Only members of this pact can do that.")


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


def _view(reward: PactReward, accepted: List[str]) -> Dict:
    return {
        "id": reward.id, "pact_id": reward.pact_id, "created_by": reward.created_by, "kind": reward.kind,
        "text": reward.text, "applies_to": reward.applies_to, "accepted_by": accepted,
        "created_at": reward.created_at.isoformat(),
    }


def _accepted(session: Session, reward_id: int) -> List[str]:
    return [a.user_id for a in session.exec(
        select(PactRewardAcceptance).where(PactRewardAcceptance.reward_id == reward_id)).all()]


def add_reward(pact_id: str, created_by: str, kind: str, text: str, applies_to: str) -> Dict:
    if kind not in APPLIES_TO:
        raise RewardError("Choose a reward or a forfeit.")
    if applies_to not in APPLIES_TO[kind]:
        raise RewardError(f"A {kind} can apply to: {', '.join(APPLIES_TO[kind])}.")
    cleaned = validate_text(text)
    _require_member(pact_id, created_by)
    with Session(get_engine()) as s:
        count = len(s.exec(select(PactReward).where(PactReward.pact_id == pact_id, PactReward.active == True)).all())  # noqa: E712
        if count >= MAX_PER_PACT:
            raise RewardError(f"A pact can have at most {MAX_PER_PACT} of these.")
        reward = PactReward(pact_id=pact_id, created_by=created_by, kind=kind, text=cleaned, applies_to=applies_to)
        s.add(reward)
        s.commit()
        s.refresh(reward)
        accepted: List[str] = []
        if kind == "forfeit":  # proposing a forfeit means you're in
            s.add(PactRewardAcceptance(reward_id=reward.id, user_id=created_by))
            s.commit()
            accepted = [created_by]
        return _view(reward, accepted)


def list_rewards(pact_id: str) -> List[Dict]:
    with Session(get_engine()) as s:
        rewards = s.exec(select(PactReward).where(PactReward.pact_id == pact_id, PactReward.active == True)  # noqa: E712
                         .order_by(PactReward.id)).all()
        return [_view(r, _accepted(s, r.id)) for r in rewards]


def accept(reward_id: int, user_id: str) -> Dict:
    with Session(get_engine()) as s:
        reward = s.get(PactReward, reward_id)
        if reward is None or not reward.active:
            raise RewardError("No such reward.")
        _require_member(reward.pact_id, user_id)
        if user_id not in _accepted(s, reward_id):
            s.add(PactRewardAcceptance(reward_id=reward_id, user_id=user_id))
            s.commit()
        return _view(reward, _accepted(s, reward_id))


def remove(reward_id: int, user_id: str) -> None:
    with Session(get_engine()) as s:
        reward = s.get(PactReward, reward_id)
        if reward is None or not reward.active:
            raise RewardError("No such reward.")
        if reward.created_by != user_id:
            raise RewardError("Only the person who added it can remove it.")
        reward.active = False
        s.add(reward)
        s.commit()


def resolve(pact_id: str, standings: List[MemberStanding]) -> List[RewardOutcome]:
    """Who gets (or does) what at the end of a pact."""
    if not standings:
        return []
    top = max(m.completion_pct for m in standings)
    team_won = any(m.team_won for m in standings)
    outcomes = []
    with Session(get_engine()) as s:
        rewards = s.exec(select(PactReward).where(PactReward.pact_id == pact_id, PactReward.active == True)  # noqa: E712
                         .order_by(PactReward.id)).all()
        for r in rewards:
            if r.applies_to == "top_finisher":
                people = [m.user_id for m in standings if m.completion_pct == top and top > 0]
            elif r.applies_to == "everyone_who_beat_their_normal":
                people = [m.user_id for m in standings if m.beat_normal]
            elif r.applies_to == "whole_group_if_team_wins":
                people = [m.user_id for m in standings] if team_won else []
            else:  # everyone_who_missed: only members who opted in
                opted_in = set(_accepted(s, r.id))
                people = [m.user_id for m in standings if not m.beat_normal and m.user_id in opted_in]
            outcomes.append(RewardOutcome(reward_id=r.id, kind=r.kind, text=r.text, created_by=r.created_by,
                                          recipients=people))
    return outcomes
