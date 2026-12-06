"""Healthy-play safeguards: the training load cap and excused rest days.

See DECISIONS.md, "Healthy-play safeguards".
"""
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, timedelta

ACWR_LIMIT = 1.5  # acute:chronic workload ratio above which training stops counting
ACUTE_DAYS = 7
CHRONIC_DAYS = 28
MIN_CHRONIC_DAYS = 14  # too little history to judge "usual" load: no cap

LOW_RECOVERY_SCORE = 33  # SensorBio recovery score (0-100) at or below this = low
MAX_EXCUSED_PER_WEEK = 2


def load_capped_value(day: date, value: float, load_history: Mapping[date, float]) -> float:
    """How much of `value` counts, so the last 7 days stay within 1.5x the usual week.

    `load_history` holds the person's actual (uncapped) daily load, before and during
    the pact. The usual week is the average over the previous 28 days with data.
    """
    chronic_days = [load_history[d] for d in
                    (day - timedelta(days=i) for i in range(1, CHRONIC_DAYS + 1)) if d in load_history]
    if len(chronic_days) < MIN_CHRONIC_DAYS:
        return value
    usual_week = sum(chronic_days) / (len(chronic_days) / 7)
    if usual_week <= 0:
        return value  # starting from nothing: don't block a beginner
    last_six_days = sum(load_history.get(day - timedelta(days=i), 0.0) for i in range(1, ACUTE_DAYS))
    allowed_today = max(0.0, ACWR_LIMIT * usual_week - last_six_days)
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
