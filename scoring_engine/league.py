"""Promotion and relegation after matched fitness pacts ("leagues").

Tiers work like Duolingo leagues (competition_notes.md): data places a person once
(tiers.compute_tiers), then matched-pact results move them.
- First place (ties included) moves up one tier; last place moves down one, but only
  in groups of MIN_GROUP_FOR_RELEGATION+ people with data, so nobody stays the weakest
  member of every group (Kohler-effect research: always being last makes people quit).
- Members with no data in the pact don't move: they weren't really competing.
- Only fitness pacts move fitness tiers (steps, activity, workouts). Sleep and stress
  goals have no "advanced" version.
- Each move is a TierMove row (one per person and pact) plus a new UserTier row, so
  rerunning never moves anyone twice. Runs in the refresh pass after scoring.
"""
import logging
from collections.abc import Mapping
from datetime import date
from typing import Optional

from sqlalchemy import func
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from DB.bioprofiles_DB.models import TierMove, UserTier
from DB.engine import session_scope
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import MemberStatus, Pact, PactMember, PactMode, PactStatus
from DB.scores_DB.models import DailyScore, PactStanding
from scoring_engine import store
from scoring_engine.rule_adapter import TRAINING_METRICS, RuleError, parse_rule
from scoring_engine.tiers import DOMAIN, N_TIERS

log = logging.getLogger(__name__)

FITNESS_METRICS = TRAINING_METRICS | {"steps", "step_distance_mi", "step_calories"}
MIN_GROUP_FOR_RELEGATION = 3


def moves(ranks: Mapping[int, int], tiers: Mapping[int, int], n_tiers: int = N_TIERS) -> dict[int, int]:
    """{user: +1 or -1} from final ranks (members with data only) and current tiers.

    Pure. Users already at the top (or bottom) tier don't move further.
    """
    ranked = {u: r for u, r in ranks.items() if u in tiers}
    if len(ranked) < 2:
        return {}
    best, worst = min(ranked.values()), max(ranked.values())
    if best == worst:  # everyone tied: nobody stands out
        return {}
    out = {}
    for user, rank in ranked.items():
        if rank == best and tiers[user] < n_tiers:
            out[user] = 1
        elif rank == worst and len(ranked) >= MIN_GROUP_FOR_RELEGATION and tiers[user] > 1:
            out[user] = -1
    return out


def _is_fitness_pact(session: Session, pact: Pact) -> bool:
    rule = session.get(GoalRule, pact.goal_rule_id)
    try:
        return rule is not None and parse_rule(rule.rule_json).primary.metric in FITNESS_METRICS
    except RuleError:
        return False


def _final_ranks(session: Session, pact: Pact) -> Optional[dict[int, int]]:
    """Ranks of active members with data, once standings cover the last day; else None."""
    newest = session.exec(select(func.max(PactStanding.as_of)).where(PactStanding.pact_id == pact.id)).one()
    if newest is None or newest < pact.end_date:
        return None  # not scored to the end yet
    active = set(session.exec(select(PactMember.user_id).where(
        PactMember.pact_id == pact.id, PactMember.status == MemberStatus.ACTIVE)))
    with_data = set(session.exec(select(DailyScore.user_id).where(
        DailyScore.pact_id == pact.id, DailyScore.raw_value.is_not(None))))
    rows = session.exec(select(PactStanding).where(PactStanding.pact_id == pact.id,
                                                   PactStanding.as_of == newest))
    return {s.user_id: s.rank for s in rows if s.user_id in active & with_data}


def _current_tiers(session: Session, users) -> dict[int, int]:
    out: dict[int, tuple[date, int]] = {}
    for row in session.exec(select(UserTier).where(UserTier.user_id.in_(list(users)),
                                                   UserTier.domain == DOMAIN)):
        if row.user_id not in out or row.as_of >= out[row.user_id][0]:
            out[row.user_id] = (row.as_of, row.tier)
    return {u: tier for u, (_, tier) in out.items()}


def apply_league_moves(engine: Engine, today: date) -> dict[str, int]:
    """Promote and relegate after every ended matched fitness pact not handled yet."""
    promoted = relegated = 0
    with session_scope(engine) as session:
        handled = set(session.exec(select(TierMove.pact_id)))
        pacts = session.exec(select(Pact).where(Pact.mode == PactMode.MATCHED,
                                                Pact.status == PactStatus.ENDED))
        for pact in pacts:
            if pact.id in handled or not _is_fitness_pact(session, pact):
                continue
            ranks = _final_ranks(session, pact)
            if not ranks:
                continue
            tiers = _current_tiers(session, ranks)
            for user, change in moves(ranks, tiers).items():
                new_tier = tiers[user] + change
                session.add(TierMove(user_id=user, pact_id=pact.id, change=change,
                                     from_tier=tiers[user], to_tier=new_tier))
                store.save_tiers(session, [{"user_id": user, "domain": DOMAIN, "as_of": today,
                                            "tier": new_tier}])
                promoted, relegated = promoted + (change > 0), relegated + (change < 0)
            session.flush()
    log.info("League: %s promoted, %s relegated", promoted, relegated)
    return {"promoted": promoted, "relegated": relegated}
