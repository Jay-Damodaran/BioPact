"""Automatic flags from daily data. Pure functions: no database.

Three checks, on gameable activity and sleep metrics only. Heart rate, HRV, recovery and
the other vitals are never flagged: an odd vital is a wellness matter, not cheating, and
flagging it could read like a diagnosis.

- impossible_value: beyond what a person can do in a day (HARD_LIMITS).
- spike:            beyond anything the person has done lately: >= SPIKE_OVER_BEST x their best
                    day in the history, >= SPIKE_RATIO x their normal and >= SPIKE_Z robust SDs.
- shared_device:    two people with identical step counts on several of the same days.

A FlagHit names the user, day, kind and metric. Never the value.
"""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from itertools import combinations

from scoring_engine.baselines import compute_baseline

EXERCISE_TYPES = ("gym", "running", "cycling", "walking", "yoga", "pickleball")
HARD_LIMITS: dict[str, float] = {
    "steps": 60000, "step_distance_mi": 30, "step_active_min": 600,
    "active_calories": 4000, "workout_calories": 4000, "step_calories": 3000,
    "workouts": 6, "workout_minutes": 600, "meditation_sessions": 10, "meditation_minutes": 600,
    "sleep_duration_min": 960, "time_in_bed_min": 1080, "light_sleep_min": 900,
    "deep_sleep_min": 360, "rem_sleep_min": 360,
    **{f"{kind}_minutes": 600 for kind in EXERCISE_TYPES},
    **{f"{kind}_sessions": 6 for kind in EXERCISE_TYPES},
}
SPIKE_METRICS = frozenset({"steps", "step_distance_mi", "step_active_min", "active_calories",
                           "workout_calories", "workout_minutes", "meditation_minutes",
                           *(f"{kind}_minutes" for kind in EXERCISE_TYPES)})
SPIKE_RATIO = 3.0  # at least 3x the person's normal...
SPIKE_Z = 6.0  # ...and at least 6 robust SDs above it
SPIKE_OVER_BEST = 2.0  # ...and at least double their best day in the history
SPIKE_MIN_HISTORY = 14  # days of history before a spike can be judged (one odd week isn't a normal)
SHARED_METRIC = "steps"
SHARED_MIN_DAYS = 3  # identical counts on this many days
SHARED_MIN_VALUE = 1000  # small counts can match by chance

Series = Mapping[date, float]


@dataclass(frozen=True)
class FlagHit:
    user_id: int
    day: date
    kind: str  # impossible_value | spike | shared_device
    metric: str


def impossible_values(user_id: int, metrics: Mapping[str, Series], days: Iterable[date]) -> list[FlagHit]:
    wanted = set(days)
    return [FlagHit(user_id, day, "impossible_value", metric)
            for metric, limit in HARD_LIMITS.items()
            for day, value in metrics.get(metric, {}).items() if day in wanted and value > limit]


def spikes(user_id: int, metrics: Mapping[str, Series], days: Iterable[date]) -> list[FlagHit]:
    """Days far above the person's normal, judged against the days before each one."""
    hits = []
    for day in days:
        for metric in SPIKE_METRICS:
            series = metrics.get(metric, {})
            value = series.get(day)
            history = [v for d, v in series.items() if d < day]
            if value is None or len(history) < SPIKE_MIN_HISTORY:
                continue
            base = compute_baseline(history)
            if base and base.center > 0 and value >= SPIKE_RATIO * base.center \
                    and value >= SPIKE_OVER_BEST * max(history) \
                    and (value - base.center) / base.spread >= SPIKE_Z:
                hits.append(FlagHit(user_id, day, "spike", metric))
    return hits


def shared_devices(steps_by_user: Mapping[int, Series], days: Iterable[date]) -> list[FlagHit]:
    """Pairs of people whose step counts match exactly on SHARED_MIN_DAYS or more days."""
    wanted = set(days)
    by_value: dict[tuple[date, float], list[int]] = defaultdict(list)
    for user_id, series in steps_by_user.items():
        for day, value in series.items():
            if day in wanted and value >= SHARED_MIN_VALUE:
                by_value[(day, value)].append(user_id)
    matches: dict[tuple[int, int], set[date]] = defaultdict(set)
    for (day, _), users in by_value.items():
        for a, b in combinations(sorted(users), 2):
            matches[(a, b)].add(day)
    hits = set()
    for (a, b), shared in matches.items():
        if len(shared) >= SHARED_MIN_DAYS:
            hits |= {FlagHit(u, d, "shared_device", SHARED_METRIC) for u in (a, b) for d in shared}
    return sorted(hits, key=lambda h: (h.user_id, h.day))
