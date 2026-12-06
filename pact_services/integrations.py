"""Everything pact_services needs from other people's modules, in one place.

If Jay's or Bilal's interfaces change, only this file changes. Calls only point down
(pact_services -> goal_compiler, scoring tables, coupon_catalog, user_defined_rewards),
never back up.

Bilal's modules are imported lazily: until his branch is merged, pact_services falls
back to Jay's tables so the app still runs.
"""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlmodel import Session, func, select

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.bioprofiles_DB.models import UserTier
from DB.coupons_DB.models import Coupon
from DB.goal_DB.models import GoalRule
from DB.scores_DB.models import DailyScore, PactStanding
from scoring_engine.interface import check_eligibility
from scoring_engine.rule_adapter import RuleError, parse_rule  # Jay: the one reader of rule JSON
from scoring_engine.tiers import N_TIERS

DEFAULT_PERIOD_DAYS = 7
TOP_TIER = N_TIERS  # tiers run 1 (least active) to N_TIERS (most active)

# How a metric's real numbers read on a head-to-head leaderboard ("18.2 mi").
_UNIT_LABELS = {"miles": "mi", "minutes": "min", "kcal": "kcal", "percent": "%"}
_COUNT_LABELS = {"steps": "steps", "workouts": "workouts", "awakenings": "awakenings"}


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
    metric: Optional[str] = None  # the rule's primary metric; None if unknown
    lower_is_better: bool = False  # True for "at most" and "stay near your usual" goals

    @property
    def private(self) -> bool:
        """Heart rate, HRV, recovery and the like: never shown raw to another person."""
        info = CATALOGUE.get(self.metric) if self.metric else None
        return info.private if info else False

    @property
    def unit_label(self) -> Optional[str]:
        info = CATALOGUE.get(self.metric) if self.metric else None
        if info is None:
            return None
        if info.unit == "count":
            return _COUNT_LABELS.get(self.metric, "sessions" if self.metric.endswith("_sessions") else "")
        if self.lower_is_better and info.unit.startswith("minutes"):
            return "min"
        return _UNIT_LABELS.get(info.unit, "")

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
        rule = gc.get_rule(rule_id, session=session)  # same transaction: sees unsaved rows
        if rule is None:
            return None
        metric, lower = _primary(rule.model_dump() if hasattr(rule, "model_dump") else None)
        return RuleInfo(rule_id=rule_id, title=rule.title, summary=rule.summary,
                        category=rule.category, trackable=rule.trackable,
                        period_days=rule.period_days or DEFAULT_PERIOD_DAYS,
                        days_required=rule.days_required, metric=metric, lower_is_better=lower)
    # Fallback: Jay's GoalRule table. Its rule_json is read only through Jay's parse_rule.
    row = session.get(GoalRule, rule_id)
    if row is None:
        return None
    metric, lower = _primary(row.rule_json)
    return RuleInfo(rule_id=rule_id, title=row.goal_text, summary=row.goal_text, category=None,
                    trackable=row.measurable and row.user_approved is not False,
                    metric=metric, lower_is_better=lower)


def eligibility_problems(session: Session, rule_id: int, user_id: int,
                         as_of: Optional[date] = None) -> list[str]:
    """Why this person can't take on this goal yet; [] when they can.

    Jay's check: goals relative to your normal need a usable normal (a few days of data,
    and above zero for "% of normal"). Messages mention only the person's own data.
    as_of: the last day the normal may use (the day before the pact starts); None = yesterday.
    """
    row = session.get(GoalRule, rule_id)
    if row is None:
        return []
    try:
        return check_eligibility(row.rule_json, user_id, engine=session.get_bind(), as_of=as_of)
    except RuleError:
        return []  # not scorable: creation already refuses untrackable goals


def _primary(rule_json) -> tuple[Optional[str], bool]:
    """(primary metric, lower is better) as the scoring engine sees the rule, or (None, False)."""
    if rule_json is None:
        return None, False
    try:
        spec = parse_rule(rule_json)
    except RuleError:
        return None, False
    return spec.primary.metric, spec.lower_is_better


def offer_details(session: Session, coupon_id: Optional[int]) -> Optional[dict]:
    """Sponsor and title of a reward offer, for display. None if unknown.
    Reads Jay's Coupon table; codes and redemption stay in Bilal's coupon_catalog."""
    if coupon_id is None:
        return None
    row = session.get(Coupon, coupon_id)
    if row is None:
        return None
    return {"sponsor": row.sponsor, "title": row.title, "description": row.description}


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
    """Days the member reached their goal (progress >= 1)."""
    stmt = select(func.count()).select_from(DailyScore).where(
        DailyScore.pact_id == pact_id, DailyScore.user_id == user_id,
        DailyScore.progress >= 1.0)
    return session.exec(stmt).one()


def days_excused(session: Session, pact_id: int, user_id: int) -> int:
    """Low-recovery rest days the scoring engine excused; they don't count against the goal."""
    stmt = select(func.count()).select_from(DailyScore).where(
        DailyScore.pact_id == pact_id, DailyScore.user_id == user_id, DailyScore.excused == True)  # noqa: E712
    return session.exec(stmt).one()


def issue_sponsor_coupons(session: Session, pact_id: int, category: Optional[str], reward_choice: str,
                          offer_id: Optional[int], winners: list[tuple[int, int]]) -> list[dict]:
    """Hand first place to coupon_catalog. winners = [(user_id, days_with_data)].

    Returns the wallet entries Bilal's code created, or [] when coupon_catalog isn't merged.
    Safe to call twice (Bilal's issue_rewards is idempotent).

    Passes settlement's session so Bilal's writes join its transaction. With a separate
    connection, SQLite waits on settlement's open write and fails with "database is locked".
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
    ), session=session)


def resolve_friend_rewards(session: Session, pact_id: int, standings: list[dict]) -> list[dict]:
    """Hand the final places to user_defined_rewards. standings = [{user_id, place, met_goal, team_won}].

    Bilal's MemberStanding calls the field `beat_normal`; it means "met the goal on enough
    days over the whole pact", not "did better than their own normal"."""
    try:
        from user_defined_rewards.service import MemberStanding, resolve  # Bilal
    except ImportError:
        return []
    outcomes = resolve(str(pact_id), [
        MemberStanding(user_id=str(s["user_id"]), place=s["place"],
                       beat_normal=s["met_goal"], team_won=s["team_won"])
        for s in standings
    ], session=session)  # same transaction as settlement (see issue_sponsor_coupons)
    return [o.model_dump() if hasattr(o, "model_dump") else dict(o) for o in outcomes]


def raw_totals(session: Session, pact_id: int, lower_is_better: bool) -> dict[int, float]:
    """user_id -> the real number a head-to-head leaderboard shows, from the scored days.

    Higher-is-better goals: the total so far (e.g. miles this week), after the scoring
    engine's caps. Lower-is-better goals: the average per day. Days with no data are
    left out. Only for raw-ranked pacts whose members agreed to share their numbers.
    """
    latest: dict[tuple[int, object], DailyScore] = {}
    rows = session.exec(select(DailyScore).where(DailyScore.pact_id == pact_id)).all()
    for row in rows:
        key = (row.user_id, row.day)
        if key not in latest or row.computed_at >= latest[key].computed_at:
            latest[key] = row
    per_user: dict[int, list[float]] = {}
    for (user_id, _), row in latest.items():
        if row.raw_value is not None and not row.excused:
            per_user.setdefault(user_id, []).append(row.points)
    return {u: (sum(v) / len(v) if lower_is_better else sum(v)) for u, v in per_user.items()}
