"""Turns an approved goal_compiler rule into a pact with a mode, period and group size.
A solo pact is just create_pact(mode="solo"); the caller then adds the creator with
membership.join.

Head-to-head pacts ("who runs the most miles this week") use ranking_mode=raw: members
are ranked by their real numbers and see each other's totals, so everyone agrees to
that when they join (membership.join). Raw ranking is never allowed on private metrics
(heart rate, HRV, recovery).

Start dates: solo and matched pacts start today (everyone is already in). Friend pacts
start tomorrow by default so friends have time to join.
"""
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session

from DB.pacts_DB.models import Pact, PactMode, RankingMode
from pact_services import integrations, store
from pact_services.errors import PactError

MIN_GROUP = 2
MAX_GROUP = 12
DEFAULT_FRIENDS_SIZE = 6


def create_pact(
    session: Session,
    creator_id: int,
    goal_rule_id: int,
    mode: PactMode,
    *,
    today: date,
    ranking_mode: Optional[RankingMode] = None,
    start_date: Optional[date] = None,
    period_days: Optional[int] = None,
    max_members: Optional[int] = None,
    reward_coupon_id: Optional[int] = None,
    reward_friend_id: Optional[int] = None,
    reward_is_surprise: bool = False,
) -> Pact:
    rule = integrations.get_rule_info(session, goal_rule_id)
    if rule is None:
        raise PactError("We couldn't find that goal. Create it again.", 404)
    if not rule.trackable:
        raise PactError("This goal can't be tracked with the wristband, so it can't become a pact.")

    # The normal as it stands before the pact (today may be in the past for replayed pacts).
    problems = integrations.eligibility_problems(session, goal_rule_id, creator_id,
                                                 as_of=today - timedelta(days=1))
    if problems:
        raise PactError(" ".join(problems))

    if mode != PactMode.SOLO and ranking_mode == RankingMode.RAW and rule.private:
        raise PactError("This goal uses private health data, so it can't be a head-to-head race. "
                        "Try \"Beat your normal\" instead.")

    if mode == PactMode.SOLO:
        # Solo has no one to beat: you win by meeting the goal, which completion measures.
        ranking_mode = RankingMode.COMPLETION
        size = 1
    elif mode == PactMode.FRIENDS:
        size = max_members or DEFAULT_FRIENDS_SIZE
        if not MIN_GROUP <= size <= MAX_GROUP:
            raise PactError(f"A friend pact can have {MIN_GROUP} to {MAX_GROUP} people.")
    else:  # matched: matchmaking sets the size to the group it formed
        size = max_members or DEFAULT_FRIENDS_SIZE

    if start_date is None:
        start_date = today + timedelta(days=1) if mode == PactMode.FRIENDS else today
    if start_date < today:
        raise PactError("A pact can't start in the past.")
    days = period_days or rule.period_days
    if not 1 <= days <= 28:
        raise PactError("A pact lasts between 1 and 28 days.")

    if reward_coupon_id is not None:
        try:
            integrations.check_offer(session, reward_coupon_id)
        except integrations.IntegrationError as e:
            raise PactError(str(e)) from e

    pact = Pact(
        goal_rule_id=goal_rule_id,
        mode=mode,
        ranking_mode=ranking_mode,
        creator_id=creator_id,
        start_date=start_date,
        end_date=start_date + timedelta(days=days - 1),  # last day that counts
        max_members=size,
        reward_coupon_id=reward_coupon_id,
        reward_friend_id=reward_friend_id,
        reward_is_surprise=reward_is_surprise,
    )
    return store.add_pact(session, pact)
