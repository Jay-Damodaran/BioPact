"""Demo pacts: ready-made pacts over real and demo people, so every screen has content.

    python -m demo.seed_pacts [--anchor YYYY-MM-DD]

Real participants agreed to share their data for the hackathon (DECISIONS.md, "Season
replay and demo pacts"); their consent records are created on that basis, with raw-number
sharing off. Raw ("race") ranking is only used in the pact made of demo people.

Everything goes through the owning modules: pacts and members through pact_services,
consent through login_consent, rules from goal_compiler's saved rules, scores through
scoring_engine. Nothing here writes a table directly.

Dates are relative to the anchor: by default the day after the last day of real data, so
the pacts line up with the data available. Rerunning skips pacts that already exist.
"""
import argparse
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from DB.bioprofiles_DB.models import DailyMetric
from DB.engine import get_engine, init_db, session_scope
from DB.pacts_DB.models import Pact, PactMember, PactMode, RankingMode
from DB.users_DB.models import User

DEMO_PREFIX = "demo:"


@dataclass(frozen=True)
class PactPlan:
    key: str
    rule_title: str  # a saved goal_compiler rule (agent/seed_rules.json)
    mode: PactMode
    ranking: RankingMode
    start: int  # days relative to the anchor (negative = in the past)
    length: int
    demo_members: tuple[str, ...]  # demo keys; the first creates the pact
    real_members: int = 0  # how many real participants to add (most data first)
    real_metric: str = "steps"  # who counts as having data for this pact
    settle: bool = False  # end and settle it (a finished pact with a winner)


PLANS = (
    PactPlan("steps-showdown", "Beat your normal steps", PactMode.FRIENDS, RankingMode.IMPROVEMENT,
             start=-6, length=10, demo_members=("maya", "leo"), real_members=4),
    PactPlan("sleep-squad", "Seven to nine hours", PactMode.FRIENDS, RankingMode.COMPLETION,
             start=-9, length=14, demo_members=("jordan", "priya", "alex"), real_members=3,
             real_metric="sleep_duration_min"),
    PactPlan("gym-race", "Three workouts a week", PactMode.FRIENDS, RankingMode.RAW,
             start=-13, length=14, demo_members=("sam", "alex", "leo")),
    PactPlan("priya-meditation", "Meditate most days", PactMode.SOLO, RankingMode.COMPLETION,
             start=-6, length=10, demo_members=("priya",)),
    # Demo people only, so the winner (Maya) can log in and open her reward: real
    # participants have no login.
    PactPlan("maya-won-steps", "Beat your normal steps", PactMode.FRIENDS, RankingMode.IMPROVEMENT,
             start=-8, length=7, demo_members=("maya", "leo", "jordan", "alex"), settle=True),
    # Real participants only, real winner. People who claimed an account (demo.claim_account)
    # are put in first, so they can log in and see their real result.
    PactPlan("real-week-steps", "Beat your normal steps", PactMode.FRIENDS, RankingMode.IMPROVEMENT,
             start=-8, length=7, demo_members=(), real_members=6, settle=True),
)


@dataclass
class Outcome:
    key: str
    pact_id: Optional[int] = None
    members: int = 0
    skipped: list[str] = field(default_factory=list)  # why some people were left out
    note: str = ""


def use_engine_everywhere(engine: Engine) -> None:
    """Point every module that keeps its own engine at this database."""
    from coupon_catalog import store as coupons
    from goal_compiler import store as goals
    from login_consent import db as login_db
    from user_defined_rewards import store as rewards
    for module in (goals, coupons, rewards, login_db):
        module.use_engine(engine)


def default_anchor(session: Session) -> date:
    last = session.exec(select(func.max(DailyMetric.day)).where(DailyMetric.source == "sensorbio")).one()
    return (last or date.today()) + timedelta(days=1)


def _rule_ids() -> dict[str, tuple[int, str]]:
    from goal_compiler import service as goals
    goals.seed_saved_rules()
    return {r.rule.title: (r.rule_id, r.rule.model_dump_json())
            for r in goals.list_saved(approved_only=False, limit=500)}


def _demo_ids(session: Session) -> dict[str, int]:
    rows = session.exec(select(User).where(User.sensorbio_user_id.like(f"{DEMO_PREFIX}%")))
    return {u.sensorbio_user_id[len(DEMO_PREFIX):]: u.id for u in rows}


def _real_candidates(session: Session, metric: str, start: date, end: date) -> list[int]:
    """Real participants ordered by how many days of `metric` they have in the window."""
    days = func.count(DailyMetric.id)
    rows = session.exec(
        select(DailyMetric.user_id, days).join(User, User.id == DailyMetric.user_id)
        .where(DailyMetric.metric == metric, DailyMetric.source == "sensorbio",
               DailyMetric.day >= start, DailyMetric.day <= end)
        .group_by(DailyMetric.user_id).order_by(days.desc(), DailyMetric.user_id))
    return [user_id for user_id, _ in rows]


def _ensure_consent(session: Session, user_id: int) -> None:
    from login_consent import service as consent
    if not consent.has_consented(session, user_id):
        consent.record_consent(session, user_id, share_progress=True, share_raw_values=False)


def _exists(session: Session, plan: PactPlan, creator: Optional[int], rule_id: int,
            start: date) -> Optional[int]:
    """This plan's pact, if made before: same goal and dates, and the same demo creator
    (real-only pacts: a creator who isn't a demo person)."""
    demo_ids = set(_demo_ids(session).values())
    for pact in session.exec(select(Pact).where(
            Pact.goal_rule_id == rule_id, Pact.start_date == start,
            Pact.end_date == start + timedelta(days=plan.length - 1))):
        if (pact.creator_id == creator) if creator else (pact.creator_id not in demo_ids):
            return pact.id
    return None


def claimed_accounts(session: Session) -> list[int]:
    """Real participants who claimed an account (demo.claim_account), oldest first."""
    from DB.users_DB.models import Credential
    return list(session.exec(
        select(Credential.user_id).join(User, User.id == Credential.user_id)
        .where(User.sensorbio_user_id.is_not(None), User.sensorbio_user_id.not_like(f"{DEMO_PREFIX}%"))
        .order_by(Credential.id)))


def saved_anchor(session: Session, rules: dict[str, tuple[int, str]]) -> Optional[date]:
    """The anchor an earlier run used (from its first pact), so reruns line up after new syncs."""
    first = PLANS[0]
    creator = _demo_ids(session).get(first.demo_members[0])
    if creator is None or first.rule_title not in rules:
        return None
    start = session.exec(select(Pact.start_date).where(
        Pact.creator_id == creator, Pact.goal_rule_id == rules[first.rule_title][0],
        Pact.mode == first.mode).order_by(Pact.id)).first()
    return start - timedelta(days=first.start) if start else None


def _members(session: Session, plan: PactPlan, rule_json: str, demo: dict[str, int],
             start: date, anchor: date, out: Outcome) -> list[int]:
    from scoring_engine.interface import check_eligibility
    people = [demo[k] for k in plan.demo_members if k in demo]
    if plan.real_members:
        window_start = start - timedelta(days=28)
        candidates = _real_candidates(session, plan.real_metric, window_start, anchor)
        if not plan.demo_members:  # real-only pact: people who can log in go first
            claimed = [u for u in claimed_accounts(session) if u in candidates]
            candidates = claimed + [u for u in candidates if u not in claimed]
        for user_id in candidates:
            if len(people) - len(plan.demo_members) >= plan.real_members:
                break
            if check_eligibility(rule_json, user_id, engine=session.get_bind(), as_of=start - timedelta(days=1)):
                out.skipped.append(f"user {user_id}: no usable normal")
                continue
            people.append(user_id)
    return people


def _create(session: Session, plan: PactPlan, rule: tuple[int, str], demo: dict[str, int],
            anchor: date) -> Outcome:
    from pact_services import creation, lifecycle, membership
    out = Outcome(plan.key)
    rule_id, rule_json = rule
    missing = [k for k in plan.demo_members if k not in demo]
    if missing:
        out.note = f"demo people missing ({', '.join(missing)}): run python -m data_sync.seed"
        return out
    start = anchor + timedelta(days=plan.start)
    creator = demo[plan.demo_members[0]] if plan.demo_members else None
    existing = _exists(session, plan, creator, rule_id, start)
    if existing:
        out.pact_id, out.note = existing, "already there"
        out.members = len(session.exec(select(PactMember.id).where(PactMember.pact_id == existing)).all())
        return out
    people = _members(session, plan, rule_json, demo, start, anchor, out)
    if not plan.demo_members and len(people) < 2:
        out.note = "not enough real participants with data for this window"
        return out
    creator = creator or people[0]
    for user_id in people:
        _ensure_consent(session, user_id)
    pact = creation.create_pact(session, creator, rule_id, plan.mode, today=start,
                                ranking_mode=plan.ranking, start_date=start, period_days=plan.length,
                                max_members=max(2, len(people)) if plan.mode != PactMode.SOLO else None)
    race = membership.shows_numbers(pact)
    for user_id in people:
        membership.join(session, pact.id, user_id, share_numbers=race)
    lifecycle.start_if_due(session, pact, start)
    out.pact_id, out.members = pact.id, len(people)
    return out


def seed_pacts(engine: Engine, anchor: Optional[date] = None, plans=PLANS) -> list[Outcome]:
    from coupon_catalog import service as coupons
    from pact_services import lifecycle, store as pact_store
    from scoring_engine.run import score_pact
    init_db(engine)
    use_engine_everywhere(engine)
    coupons.seed_offers()
    rules = _rule_ids()
    with session_scope(engine) as session:
        anchor = anchor or saved_anchor(session, rules) or default_anchor(session)
        demo = _demo_ids(session)
        outcomes = []
        for plan in plans:
            if plan.rule_title not in rules:
                outcomes.append(Outcome(plan.key, note=f"saved rule '{plan.rule_title}' not found"))
                continue
            outcomes.append(_create(session, plan, rules[plan.rule_title], demo, anchor))
    scored_to = anchor - timedelta(days=1)
    for out in outcomes:
        if out.pact_id:
            score_pact(engine, out.pact_id, as_of=scored_to)
    with session_scope(engine) as session:
        for plan, out in zip(plans, outcomes):
            pact = pact_store.get_pact(session, out.pact_id) if out.pact_id else None
            if plan.settle and pact is not None and pact.status.value != "ended":
                result = lifecycle.end_and_settle(session, pact)
                out.note = f"settled: {len(result['winners'])} winner(s)"
    return outcomes


def main() -> None:
    parser = argparse.ArgumentParser(description="Create demo pacts over real and demo people.")
    parser.add_argument("--anchor", type=date.fromisoformat, default=None,
                        help="'today' for the demo pacts (default: day after the last real data)")
    args = parser.parse_args()
    for out in seed_pacts(get_engine(), args.anchor):
        extra = f" ({len(out.skipped)} people skipped: no usable normal)" if out.skipped else ""
        print(f"{out.key:<18} pact {out.pact_id}  members {out.members}  {out.note}{extra}")


if __name__ == "__main__":
    main()
