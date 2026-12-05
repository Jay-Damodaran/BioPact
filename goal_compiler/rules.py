"""What a rule means: checking it against one day, and summing up a period.

This is the single definition of rule semantics. Jay's scoring_engine calls
evaluate_day / evaluate_period with data it loads (daily values and baselines);
"test this rule on my past data" uses the same functions. Pure functions: no
database, no network.

Day values and baselines are plain dicts keyed by metric id, e.g.
    day = {"date": "2026-12-01", "steps": 8123, "sleep_duration_min": 431}
    baseline = {"steps": 7400, "sleep_duration_min": 445}
A missing metric (absent or None) means "no data that day", which is never a fail:
the day is skipped, not counted as zero.
"""
from typing import Dict, List, Literal, Mapping, Optional

from pydantic import BaseModel

from goal_compiler.schema import Condition, Rule

MAX_DAY_SCORE = 1.2  # a day can count for at most 120% of its target, so "more" stops paying

# For percent_of_baseline targets, a person's normal is never taken as lower than this.
# Without a floor, "110% of your usual workout minutes" is 0 for someone who never works
# out, and every day would count as a success.
BASELINE_FLOORS = {
    "steps": 2000,
    "workout_minutes": 10,
    "sleep_duration_min": 300,
    "deep_sleep_min": 20,
    "rem_sleep_min": 30,
    "sleep_efficiency_pct": 50,
    "sleep_latency_min": 5,
    "awake_time_min": 5,
    "sleep_score": 20,
    "activity_score": 20,
    "recovery_score": 20,
    "resting_hr_bpm": 40,
    "resting_hrv_ms": 10,
}


class ConditionResult(BaseModel):
    metric: str
    value: Optional[float]
    target_value: Optional[float]  # the absolute number the day was compared with
    met: Optional[bool]  # None = no data
    score: Optional[float]  # 0 .. MAX_DAY_SCORE, None = no data


class DayResult(BaseModel):
    date: Optional[str]
    met: Optional[bool]  # None = no data for at least one metric: skip this day
    score: Optional[float]  # weakest condition's score, capped at MAX_DAY_SCORE
    rest_day: bool  # counted as a success because recovery was low
    conditions: List[ConditionResult]


class PeriodResult(BaseModel):
    days_with_data: int
    days_met: int
    days_required: int
    completed: bool  # days_met >= days_required
    completion_pct: float  # days_met / days_required, capped at 1.0 (the leaderboard number)
    average_score: Optional[float]  # mean day score over days with data
    longest_streak: int
    comeback_days: int  # successful days that came right after a missed day


def _num(x) -> Optional[float]:
    if x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def target_value(cond: Condition, baseline: Optional[float]) -> Optional[float]:
    """The absolute number a day's value is compared with. None if a needed baseline is missing."""
    if cond.target_kind == "absolute":
        return cond.target
    if baseline is None:
        return None
    if cond.target_kind == "percent_of_baseline":
        floor = BASELINE_FLOORS.get(cond.metric, 1.0)
        return max(baseline, floor) * cond.target / 100.0
    return baseline  # distance_from_baseline: compared as a distance from the baseline


def evaluate_condition(cond: Condition, day: Mapping, baseline: Mapping) -> ConditionResult:
    value = _num(day.get(cond.metric))
    base = _num(baseline.get(cond.metric))
    tv = target_value(cond, base)
    if value is None or tv is None:
        return ConditionResult(metric=cond.metric, value=value, target_value=tv, met=None, score=None)

    if cond.comparator == "within":
        distance = abs(value - tv)
        tolerance = max(cond.target, 1e-9)
        met = distance <= tolerance
        score = 1.0 if met else tolerance / distance
    elif cond.comparator == "at_least":
        met = value >= tv
        score = MAX_DAY_SCORE if tv <= 0 else value / tv
    else:  # at_most
        met = value <= tv
        score = MAX_DAY_SCORE if value <= 0 else tv / value
    score = max(0.0, min(score, MAX_DAY_SCORE))
    return ConditionResult(metric=cond.metric, value=value, target_value=tv, met=met, score=round(score, 4))


def evaluate_day(rule: Rule, day: Mapping, baseline: Mapping, recovery_low: bool = False) -> DayResult:
    """Check one day. recovery_low comes from scoring_engine (e.g. recovery score under the
    person's 25th percentile); with rule.rest_day_credit it turns a missed day (with data)
    into a rest day."""
    results = [evaluate_condition(c, day, baseline) for c in rule.conditions]
    date = day.get("date")
    if not results or any(r.met is None for r in results):
        # No data is skipped, never credited: taking the band off must not count as a rest day.
        return DayResult(date=date, met=None, score=None, rest_day=False, conditions=results)

    met = all(r.met for r in results)
    score = min(r.score for r in results)
    if not met and rule.rest_day_credit and recovery_low:
        return DayResult(date=date, met=True, score=1.0, rest_day=True, conditions=results)
    return DayResult(date=date, met=met, score=score, rest_day=False, conditions=results)


def evaluate_period(rule: Rule, days: List[DayResult]) -> PeriodResult:
    """Sum up a period. Days must be in date order. Days with no data are skipped."""
    with_data = [d for d in days if d.met is not None]
    met_days = sum(1 for d in with_data if d.met)
    streak = longest = comebacks = 0
    previous: Optional[bool] = None
    for d in with_data:
        if d.met:
            streak += 1
            longest = max(longest, streak)
            if previous is False:
                comebacks += 1
        else:
            streak = 0
        previous = d.met
    scores = [d.score for d in with_data if d.score is not None]
    required = max(rule.days_required, 1)
    return PeriodResult(
        days_with_data=len(with_data),
        days_met=met_days,
        days_required=rule.days_required,
        completed=met_days >= required,
        completion_pct=round(min(met_days / required, 1.0), 4),
        average_score=round(sum(scores) / len(scores), 4) if scores else None,
        longest_streak=longest,
        comeback_days=comebacks,
    )


ScoringMode = Literal["improvement", "raw"]


def ranking_score(rule: Rule, day_results: List[DayResult], mode: ScoringMode) -> Optional[float]:
    """One number per member for ranking a pact; higher is better. None = no data (unranked).

    The pact creator picks the mode (Jay's decision):
      improvement  how well the member did against their OWN normal: share of the goal
                   completed, with the average day score as a tie-breaker. A beginner can
                   beat an athlete.
      raw          raw performance on the rule's first metric over days with data: the
                   average value (at_least: higher wins; at_most: lower wins; within:
                   closest to the person's normal wins).
    """
    with_data = [d for d in day_results if d.met is not None]
    if not with_data:
        return None
    if mode == "improvement":
        period = evaluate_period(rule, day_results)
        return round(period.completion_pct + (period.average_score or 0) / 100, 6)
    cond = rule.conditions[0]
    values = []
    for d in with_data:
        for c in d.conditions:
            if c.metric == cond.metric and c.value is not None:
                values.append(c.value if cond.comparator != "within" else abs(c.value - c.target_value))
    if not values:
        return None
    mean = sum(values) / len(values)
    return round(mean if cond.comparator == "at_least" else -mean, 6)


def places(scores: Mapping[str, Optional[float]]) -> Dict[str, Optional[int]]:
    """Standard competition ranking: {member: 1, 2, 2, 4, ...}. Ties share a place;
    members without a score get None."""
    scored = [s for s in scores.values() if s is not None]
    return {m: (None if s is None else 1 + sum(1 for other in scored if other > s)) for m, s in scores.items()}


def preview(rule: Rule, days: List[Dict], baseline: Mapping, low_recovery_dates: Optional[set] = None) -> Dict:
    """'Test this rule on my past data': check every day, return per-day results plus a summary."""
    low = low_recovery_dates or set()
    results = [evaluate_day(rule, d, baseline, recovery_low=d.get("date") in low) for d in days]
    return {"days": [r.model_dump() for r in results], "summary": evaluate_period(rule, results).model_dump()}
