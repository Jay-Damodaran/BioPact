"""At the end of a pact: who came first, whether the team won, who gets which reward.
Reads scores from scoring_engine (PactStanding, DailyScore); never calculates them.

- 1st place gets the pact's reward (Jay's decision). Ties share it.
- Solo pact: always ranked by completion; the member wins when scoring_engine's total
  reaches 100% (it scales "days required" to the pact's length and excuses rest days).
- Members who left or were removed are not placed.
- A member needs at least one day of data to place, so taking the band off can't win.
- Met the goal: completion-ranked pacts use the scoring engine's total (>= 100%). Other
  modes count good days against "days required", scaled to the pact's length minus
  excused rest days (5 of 7 over 28 days = 20 days, not 5).
- Team won: at least 60% of members met the goal (research report, "team meter").
- Promotion/relegation between tiers is scoring_engine's job (it owns UserTier).

Writes RewardGrant rows (through store), then hands winners to Bilal's coupon_catalog
and user_defined_rewards when they are merged. Safe to call more than once.
"""
import math
from typing import Optional

from sqlmodel import Session

from DB.pacts_DB.models import Pact, PactMode, PactStatus, RankingMode, RewardGrant
from pact_services import integrations, membership, store
from pact_services.errors import PactError

TEAM_WIN_SHARE = 0.6
COMPLETE = 1.0 - 1e-9  # completion totals are fractions; 1.0 = goal met for the whole pact
DEFAULT_SHARE = 5 / 7  # days required per day, when the rule doesn't say


def places(session: Session, pact_id: int) -> dict[int, int | None]:
    """Final places among active members, from scoring_engine's latest standings.

    Ties share a place (1, 2, 2, 4). Members with no standing or no data get None.
    """
    members = membership.member_ids(session, pact_id)
    ranked = [s for s in integrations.latest_standings(session, pact_id)
              if s.user_id in members and integrations.days_with_data(session, pact_id, s.user_id) > 0]
    result: dict[int, int | None] = {m: None for m in members}
    for s in ranked:
        result[s.user_id] = 1 + sum(1 for other in ranked if other.rank < s.rank)
    return result


def days_needed(pact: Pact, rule: Optional[integrations.RuleInfo], excused: int = 0) -> int:
    """Good days needed over the whole pact: the rule's share, scaled to the pact's length."""
    share = rule.required_days() / rule.period_days if rule else DEFAULT_SHARE
    length = (pact.end_date - pact.start_date).days + 1
    return math.ceil(share * max(length - excused, 0) - 1e-9)


def met_goal(session: Session, pact: Pact, rule: Optional[integrations.RuleInfo],
             user_id: int, total: Optional[float]) -> bool:
    """Did this member meet the goal over the whole pact?"""
    if pact.ranking_mode == RankingMode.COMPLETION:
        return total is not None and total >= COMPLETE
    needed = days_needed(pact, rule, integrations.days_excused(session, pact.id, user_id))
    return needed > 0 and integrations.days_met(session, pact.id, user_id) >= needed


def settle(session: Session, pact_id: int) -> dict:
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise PactError("That pact doesn't exist.", 404)
    if pact.status != PactStatus.ENDED:
        raise PactError("This pact hasn't ended yet.", 409)

    rule = integrations.get_rule_info(session, pact.goal_rule_id)
    place = places(session, pact_id)
    totals = {s.user_id: s.total for s in integrations.latest_standings(session, pact_id)}
    met = {m: met_goal(session, pact, rule, m, totals.get(m)) for m in place}
    if pact.mode == PactMode.SOLO:
        winners = [m for m in place if place[m] == 1 and met[m]]
        team_won = None
    else:
        winners = [m for m in place if place[m] == 1]
        team_won = bool(place) and sum(met.values()) >= TEAM_WIN_SHARE * len(place)

    already = {g.user_id for g in store.grants_for_pact(session, pact_id)}
    for user_id in winners:
        if user_id not in already:
            store.add_reward_grant(session, RewardGrant(
                pact_id=pact_id, user_id=user_id, coupon_id=pact.reward_coupon_id,
                friend_reward_id=pact.reward_friend_id))

    coupons = integrations.issue_sponsor_coupons(
        session, pact_id, rule.category if rule else None,
        reward_choice="chosen" if pact.reward_coupon_id else "surprise",
        offer_id=pact.reward_coupon_id,
        winners=[(m, integrations.days_with_data(session, pact_id, m)) for m in winners])
    friend_rewards = integrations.resolve_friend_rewards(session, pact_id, [
        {"user_id": m, "place": place[m], "met_goal": met[m], "team_won": bool(team_won)}
        for m in place
    ])
    return {
        "pact_id": pact_id,
        "places": place,
        "winners": winners,
        "met_goal": [m for m, ok in met.items() if ok],
        "team_won": team_won,
        "coupons_issued": len(coupons),
        "friend_rewards": friend_rewards,
    }
