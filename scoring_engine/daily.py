"""Scores one member's pact days under a ScoringSpec and ranking mode. Pure functions.

A day: every condition is checked; the day's share of the goal is the smallest share
across conditions (all must hold). Then, by ranking mode:
- completion:  points = share (every-day goals) or 1/0 ("N days a period" goals).
               Total = points / days required, capped at 100%. Excused days shrink "required".
- improvement: z-score of the primary metric vs the person's baseline, clipped to +-2.
- raw:         the primary metric's value after caps (WITHIN: minutes/units off normal).
"""
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Optional

from DB.pacts_DB.models import RankingMode
from scoring_engine.baselines import BaselineStats, compute_baseline
from scoring_engine.safeguards import excused_days, load_capped_value
from scoring_engine.spec import Comparator, Condition, ScoringSpec, TargetKind

IMPROVEMENT_CAP_SD = 2.0  # improvement beyond +2 SD earns nothing extra
MISSING_DAY_IMPROVEMENT = -1.0  # no data: scored 1 SD below normal, so skipping bad days doesn't pay
MET_TOLERANCE = 1e-9

Series = Mapping[date, float]


@dataclass(frozen=True)
class DayResult:
    day: date
    raw_value: Optional[float]  # primary metric (WITHIN: distance from normal); private
    progress: float  # share of the day's goal reached, 0..1
    points: float
    met: bool = False
    excused: bool = False
    capped: bool = False


@dataclass(frozen=True)
class MemberResult:
    user_id: int
    days: tuple[DayResult, ...]
    total: Optional[float]  # None = nothing to rank on (ranks last)
    baselines: Mapping[str, BaselineStats]  # per metric, from history before the pact


# --- one condition -----------------------------------------------------------------

def target_value(cond: Condition, baseline: Optional[BaselineStats]) -> Optional[float]:
    """The number a value is compared with. None when a needed baseline is missing."""
    if cond.target_kind is TargetKind.ABSOLUTE or cond.target_kind is TargetKind.DISTANCE_FROM_BASELINE:
        return cond.target
    if baseline is None or baseline.center <= 0:  # "% of 0" would be met by doing nothing
        return None
    return baseline.center * cond.target / 100


def measured(cond: Condition, value: float, baseline: Optional[BaselineStats]) -> Optional[float]:
    """What the condition compares: the value, or for WITHIN its distance from normal."""
    if cond.comparator is not Comparator.WITHIN:
        return value
    return abs(value - baseline.center) if baseline is not None else None


def condition_share(cond: Condition, value: float, baseline: Optional[BaselineStats]) -> Optional[float]:
    """Share of the condition met, 0..1. None when it can't be checked (no baseline)."""
    target, amount = target_value(cond, baseline), measured(cond, value, baseline)
    if target is None or amount is None:
        return None
    if cond.comparator is Comparator.AT_LEAST:
        return 1.0 if amount >= target else max(0.0, amount / target)
    return 1.0 if amount <= target else target / amount  # AT_MOST and WITHIN: smaller is better


# --- one member ----------------------------------------------------------------------

def _baselines(spec: ScoringSpec, history: Mapping[str, Series],
               values: Mapping[str, Series]) -> dict[str, BaselineStats]:
    """Per metric: from history before the pact, else from pact days (a new user)."""
    out = {}
    for metric in spec.metrics:
        stats = (compute_baseline(history.get(metric, {}).values())
                 or compute_baseline(values.get(metric, {}).values()))
        if stats is not None:
            out[metric] = stats
    return out


def _counted_primary(spec: ScoringSpec, mode: RankingMode, day: date, value: float,
                     load_history: Series, target: Optional[float]) -> tuple[float, bool]:
    """The primary value after the load cap and score cap. Neither ever blocks the goal itself.

    The load cap applies only to raw and improvement ranking: in completion, going past
    the goal already earns nothing.
    """
    counted = value
    if spec.load_cap and mode is not RankingMode.COMPLETION:
        goal_week = (target or 0.0) * spec.days_required * 7 / spec.period_days
        counted = load_capped_value(day, counted, load_history, goal_week)
    if spec.cap is not None and not spec.lower_is_better:
        counted = min(counted, max(spec.cap, target or 0.0))
    return counted, counted != value


def _distance_baseline(history: Series, anchor: Optional[BaselineStats]) -> Optional[BaselineStats]:
    """For WITHIN goals: the person's usual distance from their own normal."""
    if anchor is None:
        return None
    return compute_baseline(abs(v - anchor.center) for v in history.values())


def _improvement(spec: ScoringSpec, amount: float, baseline: Optional[BaselineStats]) -> float:
    if baseline is None:
        return 0.0
    z = (amount - baseline.center) / baseline.spread
    z = -z if spec.lower_is_better else z
    return max(-IMPROVEMENT_CAP_SD, min(z, IMPROVEMENT_CAP_SD))


def _missing_points(mode: RankingMode) -> float:
    return MISSING_DAY_IMPROVEMENT if mode is RankingMode.IMPROVEMENT else 0.0


def _score_day(spec: ScoringSpec, mode: RankingMode, day: date, day_values: Mapping[str, float],
               baselines: Mapping[str, BaselineStats], improvement_base: Optional[BaselineStats],
               load_history: Series) -> DayResult:
    primary = spec.primary
    counted, capped = _counted_primary(spec, mode, day, day_values[primary.metric], load_history,
                                       target_value(primary, baselines.get(primary.metric)))
    checked = {**day_values, primary.metric: counted}
    shares = [condition_share(c, checked[c.metric], baselines.get(c.metric)) for c in spec.conditions]
    if any(s is None for s in shares):  # a relative target with no baseline yet
        return DayResult(day, None, 0.0, _missing_points(mode))
    share = min(shares)
    met = share >= 1.0 - MET_TOLERANCE
    amount = measured(primary, counted, baselines.get(primary.metric))
    if mode is RankingMode.COMPLETION:
        points = share if spec.every_day else (1.0 if met else 0.0)
    elif mode is RankingMode.IMPROVEMENT:
        points = _improvement(spec, amount, improvement_base)
    else:
        points = amount
    return DayResult(day, measured(primary, day_values[primary.metric], baselines.get(primary.metric)),
                     share, points, met=met, capped=capped)


def _total(spec: ScoringSpec, mode: RankingMode, scored: Sequence[DayResult]) -> Optional[float]:
    counted_days = [r for r in scored if not r.excused]
    if not counted_days:
        return None
    if mode is RankingMode.COMPLETION:
        required = spec.days_required / spec.period_days * len(counted_days)
        return min(sum(r.points for r in counted_days) / required, 1.0)
    if mode is RankingMode.RAW and spec.lower_is_better:
        with_data = [r.points for r in counted_days if r.raw_value is not None]
        return statistics.fmean(with_data) if with_data else None
    return statistics.fmean(r.points for r in counted_days)


def score_member(spec: ScoringSpec, mode: RankingMode, user_id: int, pact_days: Sequence[date],
                 values: Mapping[str, Series], history: Mapping[str, Series],
                 recovery: Series) -> MemberResult:
    """Score a member's pact days.

    values:   metric -> day -> value on pact days.   history: the same, before the pact.
    recovery: SensorBio recovery score per day (for excused rest days).
    """
    primary = spec.primary.metric
    baselines = _baselines(spec, history, values)
    primary_base = baselines.get(primary)
    improvement_base = (_distance_baseline(history.get(primary, {}), primary_base)
                        if spec.primary.comparator is Comparator.WITHIN else primary_base)
    load_history = {**history.get(primary, {}), **values.get(primary, {})}  # actual load

    scored: dict[date, DayResult] = {}
    for day in pact_days:
        day_values = {m: values.get(m, {}).get(day) for m in spec.metrics}
        if any(v is None for v in day_values.values()):
            scored[day] = DayResult(day, None, 0.0, _missing_points(mode))
        else:
            scored[day] = _score_day(spec, mode, day, day_values, baselines, improvement_base, load_history)

    excused = (excused_days(pact_days, {d: r.met for d, r in scored.items()}, recovery)
               if spec.rest_days else frozenset())
    results = tuple(DayResult(d, r.raw_value, 0.0, 0.0, excused=True) if d in excused else r
                    for d, r in scored.items())
    return MemberResult(user_id, results, _total(spec, mode, results), baselines)
