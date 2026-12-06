"""Simulated history for demo people, so the demo has rich data to show.

    python -m data_sync.seed [--days 42] [--clear]

- Only separate demo people get simulated data; real participants' rows are never touched,
  so their baselines and scores stay real.
- Every row is marked source="simulated"; `--clear` deletes exactly those rows.
- Deterministic: the same persona and day always give the same numbers.
- Demo people are users with sensorbio_user_id "demo:<key>" (see DEMO_PREFIX).

Each persona shows off one feature (see PERSONAS). Values follow the units in
DB/bioprofiles_DB/metrics.py.
"""
import argparse
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.engine import Engine

import configs

from data_sync import store
from DB.engine import get_engine, init_db, session_scope

SOURCE = "simulated"
DEMO_PREFIX = "demo:"
DEFAULT_DAYS = 42
MAX_DAYS = 365
RECENT_DAYS = 14  # trends and overtraining happen in the last two weeks
MINUTES_PER_DAY = 1440
NOON_MIN = 720


@dataclass(frozen=True)
class Persona:
    key: str
    name: str
    story: str  # which feature this person demonstrates
    steps: float
    sleep_min: float
    midpoint_min: float  # minutes after noon (900 = 03:00)
    midpoint_sd: float = 25.0
    workout_types: tuple[str, ...] = ()
    workout_chance: float = 0.0  # chance of a workout on a given day
    workout_min: float = 45.0
    meditation_chance: float = 0.0
    meditation_min: float = 10.0
    resting_hr: float = 62.0
    hrv: float = 55.0
    trend: float = 0.0  # extra fraction by the last day (0.3 = +30% steps, sleep, workouts)
    overtrains: bool = False  # piles on workouts in the last two weeks
    rough_every: int = 0  # every Nth day: a rough night, low recovery, no workout (0 = never)


PERSONAS = (
    Persona("maya", "Maya (demo)", "beginner who improves: wins on improvement, not raw steps",
            steps=4500, sleep_min=400, midpoint_min=900, workout_types=("walking",),
            workout_chance=0.15, workout_min=25, trend=0.35, resting_hr=70, hrv=40),
    Persona("leo", "Leo (demo)", "steady athlete: high raw numbers, little improvement",
            steps=14000, sleep_min=470, midpoint_min=870, midpoint_sd=15,
            workout_types=("running", "gym", "cycling"), workout_chance=0.6, workout_min=55,
            resting_hr=52, hrv=80),
    Persona("sam", "Sam (demo)", "overtrains in the last two weeks: load cap stops it counting",
            steps=9000, sleep_min=430, midpoint_min=880, workout_types=("gym", "running"),
            workout_chance=0.35, workout_min=45, overtrains=True, resting_hr=60, hrv=60),
    Persona("priya", "Priya (demo)", "meditates most days: meditation goals",
            steps=7500, sleep_min=450, midpoint_min=870, workout_types=("yoga",),
            workout_chance=0.3, workout_min=40, meditation_chance=0.8, meditation_min=15, hrv=65),
    Persona("jordan", "Jordan (demo)", "night owl with irregular sleep: regular-bedtime goals",
            steps=6500, sleep_min=390, midpoint_min=990, midpoint_sd=75,
            workout_types=("pickleball",), workout_chance=0.15, workout_min=60, hrv=45),
    Persona("alex", "Alex (demo)", "low-recovery days: excused rest days",
            steps=8500, sleep_min=420, midpoint_min=885, workout_types=("gym", "cycling"),
            workout_chance=0.4, workout_min=40, rough_every=5, hrv=50),
)
EXERCISE_TYPES = ("gym", "running", "cycling", "walking", "yoga", "pickleball")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def _activity(p: Persona, rng: random.Random, boost: float, recent: bool, weekend: bool,
              rough: bool) -> dict:
    steps = max(500.0, rng.gauss(p.steps * boost * (0.9 if weekend else 1.0), p.steps * 0.15))
    out = {f"{kind}_{unit}": 0.0 for kind in EXERCISE_TYPES for unit in ("sessions", "minutes")}
    chance = 0.9 if p.overtrains and recent else _clamp(p.workout_chance * boost, 0, 0.95)
    trains = p.workout_types and rng.random() < chance and not rough  # rough day: people rest
    sessions = (2 if p.overtrains and recent else 1) if trains else 0
    workout_min = 0.0
    for _ in range(sessions):
        kind = rng.choice(p.workout_types)
        minutes = max(10.0, rng.gauss(p.workout_min, p.workout_min * 0.2))
        out = {**out, f"{kind}_sessions": out[f"{kind}_sessions"] + 1,
               f"{kind}_minutes": round(out[f"{kind}_minutes"] + minutes, 1)}
        workout_min += minutes
    meditating = rng.random() < p.meditation_chance
    step_cal, workout_cal = steps * 0.04, workout_min * 8
    resting_cal = rng.gauss(1550, 60)
    return {
        **out,
        "steps": round(steps), "step_distance_mi": round(steps / 2100, 2),
        "step_active_min": round(steps / 110, 1),
        "step_calories": round(step_cal), "workout_calories": round(workout_cal),
        "active_calories": round(step_cal + workout_cal), "resting_calories": round(resting_cal),
        "total_calories": round(step_cal + workout_cal + resting_cal),
        "workouts": float(sessions), "workout_minutes": round(workout_min, 1),
        "meditation_sessions": 1.0 if meditating else 0.0,
        "meditation_minutes": round(max(3.0, rng.gauss(p.meditation_min, 3)), 1) if meditating else 0.0,
        "spot_checks": 0.0,
        "activity_score": round(_clamp(steps / 120 + workout_min / 3, 5, 100)),
    }


def _sleep(p: Persona, rng: random.Random, boost: float, weekend: bool, rough: bool) -> dict:
    asleep = rng.gauss(p.sleep_min * min(boost, 1.12) + (30 if weekend else 0), 30)
    asleep = _clamp(asleep - (90 if rough else 0), 240, 600)
    awake = abs(rng.gauss(25, 10))
    latency = abs(rng.gauss(12, 8))
    midpoint = rng.gauss(p.midpoint_min + (30 if weekend else 0), p.midpoint_sd)
    onset = midpoint - (asleep + awake) / 2
    wake_after_midnight = (midpoint + (asleep + awake) / 2 + NOON_MIN) % MINUTES_PER_DAY
    deep, rem = asleep * rng.uniform(0.14, 0.22), asleep * rng.uniform(0.18, 0.25)
    return {
        "sleep_duration_min": round(asleep), "awake_time_min": round(awake),
        "time_in_bed_min": round(asleep + awake + latency),
        "sleep_efficiency_pct": round(100 * asleep / (asleep + awake), 1),
        "deep_sleep_min": round(deep), "rem_sleep_min": round(rem),
        "light_sleep_min": round(asleep - deep - rem), "sleep_latency_min": round(latency),
        "awakenings": float(max(0, round(rng.gauss(3, 1.5)))),
        "sleep_onset_min": round(onset % MINUTES_PER_DAY), "wake_time_min": round(wake_after_midnight),
        "sleep_midpoint_min": round(midpoint % MINUTES_PER_DAY),
        "sleep_score": round(_clamp(45 + (asleep - 360) / 3 + rng.gauss(0, 5), 10, 100)),
    }


def _vitals(p: Persona, rng: random.Random, asleep: float, strained: bool, rough: bool) -> dict:
    hrv = rng.gauss(p.hrv, p.hrv * 0.08) * (0.8 if strained else 1.0) * (0.75 if rough else 1.0)
    rhr = rng.gauss(p.resting_hr, 1.5) + (4 if strained else 0) + (5 if rough else 0)
    recovery = 55 + (hrv - p.hrv) * 1.2 + (asleep - p.sleep_min) / 5 + rng.gauss(0, 6)
    return {
        "resting_hr_bpm": round(rhr, 1), "resting_hrv_ms": round(hrv, 1),
        "sleep_avg_hr_bpm": round(rhr + rng.uniform(3, 7), 1), "sleep_hrv_ms": round(hrv * 1.1, 1),
        "sleep_spo2_pct": round(_clamp(rng.gauss(96.5, 0.8), 90, 100), 1),
        "sleep_resp_rate_brpm": round(rng.gauss(14, 0.8), 1),
        "recovery_score": round(_clamp(rng.uniform(15, 30) if rough else recovery, 1, 100)),
    }


def simulate_day(p: Persona, day: date, days_before_end: int) -> dict[str, float]:
    """Every catalogue metric for one persona and day. Same inputs, same numbers."""
    rng = random.Random(f"{p.key}:{day.isoformat()}")
    recent = days_before_end < RECENT_DAYS
    boost = 1.0 + (p.trend * (RECENT_DAYS - days_before_end) / RECENT_DAYS if recent else 0.0)
    weekend = day.weekday() >= 5
    rough = bool(p.rough_every) and day.toordinal() % p.rough_every == 0
    activity = _activity(p, rng, boost, recent, weekend, rough)
    sleep = _sleep(p, rng, boost, weekend, rough)
    strained = p.overtrains and recent
    return {**activity, **sleep, **_vitals(p, rng, sleep["sleep_duration_min"], strained, rough)}


def seed(engine: Engine, days: int = DEFAULT_DAYS, end: Optional[date] = None) -> dict[str, int]:
    """Write `days` days ending `end` (default yesterday) for every persona. Returns counts."""
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days must be from 1 to {MAX_DAYS}")
    end = end or datetime.now(ZoneInfo(configs.TIMEZONE)).date() - timedelta(days=1)
    rows = 0
    with session_scope(engine) as session:
        for p in PERSONAS:
            user_id = store.ensure_user(session, DEMO_PREFIX + p.key, p.name)
            for back in range(days):
                day = end - timedelta(days=back)
                rows += store.upsert_metrics(session, user_id, day, simulate_day(p, day, back), SOURCE)
    return {"people": len(PERSONAS), "days": days, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description="Add simulated history for demo people.")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--clear", action="store_true", help="delete all simulated rows and stop")
    args = parser.parse_args()
    engine = get_engine()
    init_db(engine)
    if args.clear:
        with session_scope(engine) as session:
            print({"deleted_rows": store.delete_simulated(session)})
        return
    print(seed(engine, args.days))


if __name__ == "__main__":
    main()
