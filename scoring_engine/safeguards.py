"""Healthy-play safeguards: score caps, the training load cap and excused rest days.

See DECISIONS.md, "Healthy-play safeguards".
"""
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Optional

ACWR_LIMIT = 1.5  # acute:chronic workload ratio above which training stops counting
ACUTE_DAYS = 7
CHRONIC_DAYS = 28
MIN_CHRONIC_DAYS = 14  # too little history to judge "usual" load: no cap

LOW_RECOVERY_SCORE = 33  # SensorBio recovery score (0-100) at or below this = low
MAX_EXCUSED_PER_WEEK = 2


def load_capped_value(day: date, value: float, load_history: Mapping[date, float],
                      goal_week: float = 0.0) -> float:
    """How much of `value` counts, so the last 7 days stay within 1.5x the usual week.

    `load_history` holds the person's actual (uncapped) daily load, before and during
    the pact. The usual week is the average over the previous 28 days with data.
    `goal_week` is what the goal asks for in a week: the cap never allows less than that,
    so it only stops training beyond the goal.
    """
    chronic_days = [load_history[d] for d in
                    (day - timedelta(days=i) for i in range(1, CHRONIC_DAYS + 1)) if d in load_history]
    if len(chronic_days) < MIN_CHRONIC_DAYS:
        return value
    usual_week = sum(chronic_days) / (len(chronic_days) / 7)
    if usual_week <= 0:
        return value  # starting from nothing: don't block a beginner
    last_six_days = sum(load_history.get(day - timedelta(days=i), 0.0) for i in range(1, ACUTE_DAYS))
    allowed_today = max(0.0, max(ACWR_LIMIT * usual_week, goal_week) - last_six_days)
    return min(value, allowed_today)


def excused_days(days: Iterable[date], goal_met: Mapping[date, bool],
                 recovery: Mapping[date, float]) -> frozenset[date]:
    """Low-recovery days where the goal wasn't met, at most 2 per calendar week.

    Excused days are left out of the target. They never count as a success.
    """
    per_week: Counter[tuple[int, int]] = Counter()
    excused: set[date] = set()
    for day in sorted(days):
        week = day.isocalendar()[:2]
        score = recovery.get(day)
        if (not goal_met.get(day, False) and score is not None
                and score <= LOW_RECOVERY_SCORE and per_week[week] < MAX_EXCUSED_PER_WEEK):
            excused.add(day)
            per_week[week] += 1
    return frozenset(excused)


# Score caps: per-day values above these earn nothing extra, so overdoing it never pays.
# Applied to "at least" goals on the primary metric. A target above its cap raises the cap.
_PER_TYPE_MINUTES_CAP = 120.0
_PER_TYPE_SESSIONS_CAP = 2.0
SCORE_CAPS: dict[str, float] = {
    "steps": 25000.0, "step_distance_mi": 12.0, "step_active_min": 180.0,
    "active_calories": 1500.0, "workout_calories": 1200.0, "step_calories": 1200.0,
    "workouts": _PER_TYPE_SESSIONS_CAP, "workout_minutes": _PER_TYPE_MINUTES_CAP,
    "meditation_sessions": 3.0, "meditation_minutes": 60.0,
    "sleep_duration_min": 540.0, "time_in_bed_min": 600.0, "light_sleep_min": 360.0,
    "deep_sleep_min": 150.0, "rem_sleep_min": 150.0,
    **{f"{kind}_{unit}": cap for kind in ("gym", "running", "cycling", "walking", "yoga", "pickleball")
       for unit, cap in (("sessions", _PER_TYPE_SESSIONS_CAP), ("minutes", _PER_TYPE_MINUTES_CAP))},
}


def score_cap(metric: str, target: Optional[float]) -> Optional[float]:
    """The cap for an "at least" goal on this metric, never below the goal's own target."""
    cap = SCORE_CAPS.get(metric)
    if cap is None:
        return None
    return max(cap, target) if target is not None else cap
