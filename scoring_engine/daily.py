"""Scores one member's pact days under a ScoringSpec and ranking mode. Pure functions.

Per day:  value -> (load cap) -> (score cap) -> points for the ranking mode.
Totals:
- completion:  points / days required, capped at 100%. Excused days shrink "required".
- improvement: mean of per-day z-scores vs the person's baseline, clipped to +-2.
- raw:         mean counted value (missing days count 0 when more is better).
"""
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Optional

from DB.pacts_DB.models import RankingMode
from scoring_engine.baselines import BaselineStats, compute_baseline
from scoring_engine.safeguards import excused_days, load_capped_value
from scoring_engine.spec import Direction, ScoringSpec

IMPROVEMENT_CAP_SD = 2.0  # improvement beyond +2 SD earns nothing extra
MISSING_DAY_IMPROVEMENT = -1.0  # no data: scored 1 SD below normal, so skipping bad days doesn't pay


@dataclass(frozen=True)
class DayResult:
    day: date
    raw_value: Optional[float]  # the person's actual value (never shown to others raw)
    progress: float  # fraction of the daily target reached (0..1), or points if no target
    points: float
    excused: bool = False
    capped: bool = False


@dataclass(frozen=True)
class MemberResult:
    user_id: int
    days: tuple[DayResult, ...]
    total: Optional[float]  # None = nothing to rank on (ranks last)
    baseline: Optional[BaselineStats]


def _to_deviation(values: Mapping[date, float], anchor: float) -> dict[date, float]:
    return {d: abs(v - anchor) for d, v in values.items()}


def _meets(spec: ScoringSpec, value: float) -> bool:
    if spec.threshold is None:
        return False
    return value >= spec.threshold if not spec.lower_is_better else value <= spec.threshold


def _fraction(spec: ScoringSpec, value: float) -> float:
    """Share of the daily target reached, 0..1."""
    if spec.threshold is None:
        return 0.0
    if not spec.lower_is_better:
        return max(0.0, min(value / spec.threshold, 1.0))
    return 1.0 if value <= spec.threshold else spec.threshold / value


def _counted(spec: ScoringSpec, day: date, value: float,
             load_history: Mapping[date, float]) -> tuple[float, bool]:
    counted = value
    if spec.load_cap and not spec.lower_is_better:
        counted = load_capped_value(day, counted, load_history)
    if spec.cap is not None:
        counted = min(counted, spec.cap) if not spec.lower_is_better else max(counted, spec.cap)
    return counted, counted != value


def _day_points(spec: ScoringSpec, mode: RankingMode, counted: float,
                baseline: Optional[BaselineStats]) -> float:
    if mode is RankingMode.RAW:
        return counted
    if mode is RankingMode.IMPROVEMENT:
        if baseline is None:
            return 0.0
        z = (counted - baseline.center) / baseline.spread
        z = -z if spec.lower_is_better else z
        return max(-IMPROVEMENT_CAP_SD, min(z, IMPROVEMENT_CAP_SD))
    if spec.days_per_week < 7:  # "N days a week": a day either qualifies or not
        return 1.0 if _meets(spec, counted) else 0.0
    return _fraction(spec, counted)


def _total(spec: ScoringSpec, mode: RankingMode, scored: Sequence[DayResult]) -> Optional[float]:
    counted_days = [r for r in scored if not r.excused]
    if not counted_days:
        return None
    if mode is RankingMode.COMPLETION:
        required = spec.days_per_week / 7 * len(counted_days)
        return min(sum(r.points for r in counted_days) / required, 1.0)
    if mode is RankingMode.RAW and spec.lower_is_better:
        with_data = [r.points for r in counted_days if r.raw_value is not None]
        return statistics.fmean(with_data) if with_data else None
    return statistics.fmean(r.points for r in counted_days)


def _missing_points(spec: ScoringSpec, mode: RankingMode) -> float:
    if mode is RankingMode.IMPROVEMENT:
        return MISSING_DAY_IMPROVEMENT
    return 0.0  # completion: nothing done; raw: 0 (excluded from the mean if lower is better)


def score_member(spec: ScoringSpec, mode: RankingMode, user_id: int, pact_days: Sequence[date],
                 values: Mapping[date, float], history: Mapping[date, float],
                 recovery: Mapping[date, float]) -> MemberResult:
    """Score a member's pact days.

    values:   the metric on pact days.   history: the metric before the pact (baseline).
    recovery: SensorBio recovery score per day (for excused rest days).
    """
    load_history = {**history, **values}  # actual load, before capping
    if spec.direction is Direction.CONSISTENT:
        anchor = statistics.median(history.values() or values.values() or [0.0])
        values, history = _to_deviation(values, anchor), _to_deviation(history, anchor)
    baseline = compute_baseline(history.values())

    pact_day_set = set(pact_days)
    in_pact = {d: v for d, v in values.items() if d in pact_day_set}
    met = {d: _meets(spec, v) for d, v in in_pact.items()}
    excused = excused_days(pact_days, met, recovery) if spec.rest_days else frozenset()

    results = []
    for day in pact_days:
        value = in_pact.get(day)
        if day in excused:
            results.append(DayResult(day, value, 0.0, 0.0, excused=True))
        elif value is None:
            results.append(DayResult(day, None, 0.0, _missing_points(spec, mode)))
        else:
            counted, capped = _counted(spec, day, value, load_history)
            points = _day_points(spec, mode, counted, baseline)
            progress = _fraction(spec, counted) if spec.threshold is not None else points
            results.append(DayResult(day, value, progress, points, capped=capped))
    return MemberResult(user_id, tuple(results), _total(spec, mode, results), baseline)
