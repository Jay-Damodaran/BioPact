"""Fitness tiers for matchmaking (1 = least active). Written to UserTier.

Each person's recent activity is compared with everyone else's on a few signals;
their tier comes from their average percentile. Only matchmaking reads tiers.
Once someone has been promoted or relegated (league.py), data no longer re-places them.
"""
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.engine import Engine
from sqlmodel import select

from DB.bioprofiles_DB.models import DailyMetric, TierMove
from DB.engine import session_scope
from scoring_engine import store

N_TIERS = 3  # about 20 real participants: three groups of 6-7
TIER_WINDOW_DAYS = 28
MIN_TIER_DAYS = 5
DOMAIN = "fitness"


@dataclass(frozen=True)
class Signal:
    metric: str
    summarise: Callable[[Sequence[float]], float]
    higher_is_fitter: bool = True


SIGNALS = (
    Signal("steps", statistics.median),
    Signal("step_active_min", statistics.median),
    Signal("workout_minutes", statistics.fmean),  # mostly 0s, so a median would hide them
    Signal("resting_hr_bpm", statistics.median, higher_is_fitter=False),
)


def _percentiles(values: Mapping[int, float], higher_is_better: bool) -> dict[int, float]:
    """user -> 0..1 position among users (equal values share a position)."""
    if len(values) == 1:
        return {user: 0.5 for user in values}
    ordered = sorted(set(values.values()), reverse=not higher_is_better)  # worst first
    positions = {v: i for i, v in enumerate(ordered)}
    top = max(len(ordered) - 1, 1)
    return {user: positions[v] / top for user, v in values.items()}  # worst = 0, best = 1


def fitness_scores(per_user: Mapping[int, Mapping[str, Sequence[float]]]) -> dict[int, float]:
    """user -> average percentile over the signals they have data for."""
    by_signal: dict[str, dict[int, float]] = {}
    for signal in SIGNALS:
        summaries = {u: signal.summarise(m[signal.metric]) for u, m in per_user.items()
                     if len(m.get(signal.metric, ())) >= MIN_TIER_DAYS}
        if summaries:
            by_signal[signal.metric] = _percentiles(summaries, signal.higher_is_fitter)
    scores: dict[int, float] = {}
    for user in per_user:
        mine = [pcts[user] for pcts in by_signal.values() if user in pcts]
        if mine:
            scores[user] = statistics.fmean(mine)
    return scores


def assign_tiers(scores: Mapping[int, float], n_tiers: int = N_TIERS) -> dict[int, int]:
    """Split users into n_tiers groups of near-equal size by score."""
    ordered = sorted(scores, key=lambda u: (scores[u], u))
    return {user: 1 + (i * n_tiers) // len(ordered) for i, user in enumerate(ordered)}


def compute_tiers(engine: Engine, as_of: date, n_tiers: int = N_TIERS,
                  sources: Optional[Sequence[str]] = None) -> dict[int, int]:
    """Compute and store tiers for everyone with enough recent data. Returns user -> tier."""
    start = as_of - timedelta(days=TIER_WINDOW_DAYS - 1)
    with session_scope(engine) as session:
        query = select(DailyMetric).where(
            DailyMetric.metric.in_([s.metric for s in SIGNALS]),
            DailyMetric.day >= start, DailyMetric.day <= as_of)
        if sources:
            query = query.where(DailyMetric.source.in_(list(sources)))
        per_user: dict[int, dict[str, list[float]]] = {}
        for row in session.exec(query):
            per_user.setdefault(row.user_id, {}).setdefault(row.metric, []).append(row.value)
        tiers = assign_tiers(fitness_scores(per_user), n_tiers) if per_user else {}
        in_league = set(session.exec(select(TierMove.user_id)))  # league results decide their tier now
        tiers = {u: t for u, t in tiers.items() if u not in in_league}
        store.save_tiers(session, [{"user_id": u, "domain": DOMAIN, "as_of": as_of, "tier": t}
                                   for u, t in tiers.items()])
    return tiers
