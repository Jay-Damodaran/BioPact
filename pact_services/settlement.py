"""At the end of a pact: who came first, whether the team won, who gets which reward.
Reads scores from scoring_engine (PactStanding, DailyScore); never calculates them.

- 1st place gets the pact's reward (Jay's decision). Ties share it.
- Solo pact: the member "wins" if they met the goal on enough days (Bilal's rule).
- Members who left or were removed are not placed.
- A member needs at least one day of data to place, so taking the band off can't win.
- Team won: at least 60% of members beat their normal (research report, "team meter").
- Promotion/relegation between tiers is scoring_engine's job (it owns UserTier).

Writes RewardGrant rows (through store), then hands winners to Bilal's coupon_catalog
and user_defined_rewards when they are merged. Safe to call more than once.
"""
from sqlmodel import Session

from DB.pacts_DB.models import PactMode, PactStatus, RewardGrant
from pact_services import integrations, membership, store
from pact_services.errors import PactError

TEAM_WIN_SHARE = 0.6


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


def settle(session: Session, pact_id: int) -> dict:
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise PactError("That pact doesn't exist.", 404)
    if pact.status != PactStatus.ENDED:
        raise PactError("This pact hasn't ended yet.", 409)

    rule = integrations.get_rule_info(session, pact.goal_rule_id)
    needed = rule.required_days() if rule else 5
    place = places(session, pact_id)
    beat_normal = {m: integrations.days_met(session, pact_id, m) >= needed for m in place}
    if pact.mode == PactMode.SOLO:
        winners = [m for m in place if place[m] == 1 and beat_normal[m]]
        team_won = None
    else:
        winners = [m for m in place if place[m] == 1]
        team_won = bool(place) and sum(beat_normal.values()) >= TEAM_WIN_SHARE * len(place)

    already = {g.user_id for g in store.grants_for_pact(session, pact_id)}
    for user_id in winners:
        if user_id not in already:
            store.add_reward_grant(session, RewardGrant(
                pact_id=pact_id, user_id=user_id, coupon_id=pact.reward_coupon_id,
                friend_reward_id=pact.reward_friend_id))

    coupons = integrations.issue_sponsor_coupons(
        pact_id, rule.category if rule else None,
        reward_choice="chosen" if pact.reward_coupon_id else "surprise",
        offer_id=pact.reward_coupon_id,
        winners=[(m, integrations.days_with_data(session, pact_id, m)) for m in winners])
    friend_rewards = integrations.resolve_friend_rewards(pact_id, [
        {"user_id": m, "place": place[m], "beat_normal": beat_normal[m], "team_won": bool(team_won)}
        for m in place
    ])
    return {
        "pact_id": pact_id,
        "places": place,
        "winners": winners,
        "beat_normal": [m for m, ok in beat_normal.items() if ok],
        "team_won": team_won,
        "coupons_issued": len(coupons),
        "friend_rewards": friend_rewards,
    }
