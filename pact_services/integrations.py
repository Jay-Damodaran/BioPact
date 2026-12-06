"""Everything pact_services needs from other people's modules, in one place.

If Jay's or Bilal's interfaces change, only this file changes. Calls only point down
(pact_services -> goal_compiler, scoring tables, coupon_catalog, user_defined_rewards),
never back up.

Bilal's modules are imported lazily: until his branch is merged, pact_services falls
back to Jay's tables so the app still runs.
"""
from dataclasses import dataclass
from typing import Optional

from sqlmodel import Session, func, select

from DB.bioprofiles_DB.models import UserTier
from DB.coupons_DB.models import Coupon
from DB.goal_DB.models import GoalRule
from DB.scores_DB.models import DailyScore, PactStanding

DEFAULT_PERIOD_DAYS = 7


class IntegrationError(ValueError):
    """Another module said no (e.g. an offer sold out). The message is safe to show."""


@dataclass
class RuleInfo:
    rule_id: int
    title: str
    summary: str
    category: Optional[str]  # sleep | movement | recovery | stress; None if unknown
    trackable: bool
    period_days: int = DEFAULT_PERIOD_DAYS
    days_required: Optional[int] = None  # successful days needed; None = 5 of every 7

    def required_days(self) -> int:
        if self.days_required:
            return min(self.days_required, self.period_days)
        return max(1, round(self.period_days * 5 / 7))


def _goal_service():
    try:
        from goal_compiler import service  # Bilal
    except ImportError:
        return None
    return service if hasattr(service, "get_rule") else None


def get_rule_info(session: Session, rule_id: int) -> Optional[RuleInfo]:
    """What a pact needs to know about its goal rule. None if the rule does not exist."""
    gc = _goal_service()
    if gc is not None:
        rule = gc.get_rule(rule_id)
        if rule is None:
            return None
        return RuleInfo(rule_id=rule_id, title=rule.title, summary=rule.summary,
                        category=rule.category, trackable=rule.trackable,
                        period_days=rule.period_days or DEFAULT_PERIOD_DAYS,
                        days_required=rule.days_required)
    # Fallback: Jay's GoalRule table. rule_json is never parsed here (only Bilal's code reads it).
    row = session.get(GoalRule, rule_id)
    if row is None:
        return None
    return RuleInfo(rule_id=rule_id, title=row.goal_text, summary=row.goal_text, category=None,
                    trackable=row.measurable and row.user_approved is not False)


def check_offer(session: Session, offer_id: int) -> None:
    """Raise IntegrationError if the creator's chosen sponsor offer can't be used."""
    try:
        from coupon_catalog import service as coupons  # Bilal
    except ImportError:
        coupons = None
    if coupons is not None and hasattr(coupons, "check_offer_choice"):
        try:
            coupons.check_offer_choice(offer_id)
        except Exception as e:  # CouponError; its message is written for users
            raise IntegrationError(str(e)) from e
        return
    coupon = session.get(Coupon, offer_id)
    if coupon is None or not coupon.active:
        raise IntegrationError("That reward is no longer available. Pick another one.")


def latest_tier(session: Session, user_id: int, domain: str = "fitness") -> Optional[int]:
    """The user's most recent tier from scoring_engine (1 = lowest), or None if not computed."""
    stmt = (select(UserTier).where(UserTier.user_id == user_id, UserTier.domain == domain)
            .order_by(UserTier.as_of.desc()))
    row = session.exec(stmt).first()
    return row.tier if row else None


def latest_standings(session: Session, pact_id: int) -> list[PactStanding]:
    """The newest ranking scoring_engine wrote for a pact, best first. Empty if none yet."""
    newest = session.exec(
        select(func.max(PactStanding.as_of)).where(PactStanding.pact_id == pact_id)
    ).one()
    if newest is None:
        return []
    stmt = (select(PactStanding)
            .where(PactStanding.pact_id == pact_id, PactStanding.as_of == newest)
            .order_by(PactStanding.rank, PactStanding.user_id))
    return list(session.exec(stmt))


def days_with_data(session: Session, pact_id: int, user_id: int) -> int:
    stmt = select(func.count()).select_from(DailyScore).where(
        DailyScore.pact_id == pact_id, DailyScore.user_id == user_id,
        DailyScore.raw_value.is_not(None))
    return session.exec(stmt).one()


def days_met(session: Session, pact_id: int, user_id: int) -> int:
    """Days the member reached their goal (progress >= 1). Used for "beat their normal"."""
    stmt = select(func.count()).select_from(DailyScore).where(
        DailyScore.pact_id == pact_id, DailyScore.user_id == user_id,
        DailyScore.progress >= 1.0)
    return session.exec(stmt).one()


def issue_sponsor_coupons(pact_id: int, category: Optional[str], reward_choice: str,
                          offer_id: Optional[int], winners: list[tuple[int, int]]) -> list[dict]:
    """Hand first place to coupon_catalog. winners = [(user_id, days_with_data)].

    Returns the wallet entries Bilal's code created, or [] when coupon_catalog isn't merged.
    Safe to call twice (Bilal's issue_rewards is idempotent).
    """
    try:
        from coupon_catalog.reward_rules import PactOutcome, Winner  # Bilal
        from coupon_catalog.service import issue_rewards
    except ImportError:
        return []
    return issue_rewards(PactOutcome(
        pact_id=str(pact_id), category=category or "movement",
        reward_choice=reward_choice, offer_id=offer_id,
        winners=[Winner(user_id=str(u), days_with_data=d) for u, d in winners],
    ))


def resolve_friend_rewards(pact_id: int, standings: list[dict]) -> list[dict]:
    """Hand the final places to user_defined_rewards. standings = [{user_id, place, beat_normal, team_won}]."""
    try:
        from user_defined_rewards.service import MemberStanding, resolve  # Bilal
    except ImportError:
        return []
    outcomes = resolve(str(pact_id), [
        MemberStanding(user_id=str(s["user_id"]), place=s["place"],
                       beat_normal=s["beat_normal"], team_won=s["team_won"])
        for s in standings
    ])
    return [o.model_dump() if hasattr(o, "model_dump") else dict(o) for o in outcomes]
