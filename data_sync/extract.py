"""Turns SensorBio API payloads into {metric name: value} for one day.

This is the only code that knows SensorBio's response shapes. Every function is
pure and defensive: a missing or odd field means that metric is skipped, never a
crash. A value of 0 where 0 is impossible (scores, sleep, a whole day of steps)
means "no data" and is skipped too.
"""
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

# SensorBio activity name -> our type. Exercise types count towards workouts.
EXERCISE_TYPES = {"gym workout": "gym", "running": "running", "cycling": "cycling",
                  "walking": "walking", "yoga": "yoga", "pickleball": "pickleball"}
MEDITATION = "meditation"
SPOT_CHECK = "spot check"  # a manual measurement, not an activity
MILES_PER_UNIT = {"mile": 1.0, "miles": 1.0, "mi": 1.0, "km": 0.621371}  # step distance units seen
MINUTES_PER_DAY = 1440
NOON_MIN = 720
MS_PER_MIN = 60_000

Metrics = dict[str, float]


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _positive(value: Any) -> Optional[float]:
    number = _num(value)
    return number if number is not None and number > 0 else None


def _put(out: Metrics, name: str, value: Optional[float]) -> None:
    if value is not None:
        out[name] = round(value, 3)


def extract_scores(payload: Optional[dict[str, Any]]) -> Metrics:
    out: Metrics = {}
    for section, name in (("sleep", "sleep_score"), ("activity", "activity_score"),
                          ("recovery", "recovery_score")):
        part = (payload or {}).get(section) or {}
        if not part.get("processing"):
            _put(out, name, _positive(part.get("value")))
    return out


def _local_minutes(timestamp_ms: Any, tz_offset_min: float) -> Optional[int]:
    ts = _num(timestamp_ms)
    if ts is None:
        return None
    local = datetime.fromtimestamp(ts / 1000, timezone.utc) + timedelta(minutes=tz_offset_min)
    return local.hour * 60 + local.minute


def _main_session(payload: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    sessions = [s for s in (payload or {}).get("data") or [] if isinstance(s, dict)]
    if not sessions:
        return None
    return max(sessions, key=lambda s: (_num(s.get("end_timestamp")) or 0)
               - (_num(s.get("start_timestamp")) or 0))


def extract_sleep(payload: Optional[dict[str, Any]]) -> Metrics:
    """Metrics from the longest sleep session of the night."""
    s = _main_session(payload)
    if s is None:
        return {}
    stage_minutes = [_num(s.get(k)) or 0 for k in ("light_sleep_mins", "deep_sleep_mins", "rem_sleep_mins")]
    asleep_min = sum(stage_minutes)
    if asleep_min <= 0:
        return {}
    out: Metrics = {}
    _put(out, "sleep_duration_min", asleep_min)
    start, end = _num(s.get("start_timestamp")), _num(s.get("end_timestamp"))
    if start is not None and end is not None and end > start:
        _put(out, "time_in_bed_min", (end - start) / MS_PER_MIN)
    _put(out, "awake_time_min", _num(s.get("awake_time_mins")))
    _put(out, "light_sleep_min", _num(s.get("light_sleep_mins")))
    _put(out, "deep_sleep_min", _num(s.get("deep_sleep_mins")))
    _put(out, "rem_sleep_min", _num(s.get("rem_sleep_mins")))
    _put(out, "sleep_latency_min", _num(s.get("fall_asleep_mins")))
    _put(out, "awakenings", _num(s.get("arousal_count")))

    tz_offset = _num(s.get("tz_offset")) or 0.0
    onset_ts = _num(s.get("sleep_onset")) or start
    wake_ts = _num(s.get("wakeup_time")) or end
    onset = _local_minutes(onset_ts, tz_offset)
    if onset is not None:
        _put(out, "sleep_onset_min", float((onset - NOON_MIN) % MINUTES_PER_DAY))
    wake = _local_minutes(wake_ts, tz_offset)
    if wake is not None:
        _put(out, "wake_time_min", float(wake))
    if onset_ts is not None and wake_ts is not None and wake_ts > onset_ts:
        midpoint = _local_minutes((onset_ts + wake_ts) / 2, tz_offset)
        _put(out, "sleep_midpoint_min", float((midpoint - NOON_MIN) % MINUTES_PER_DAY))
        _put(out, "sleep_efficiency_pct",
             min(100.0, 100 * asleep_min / ((wake_ts - onset_ts) / MS_PER_MIN)))

    _put(out, "sleep_avg_hr_bpm", _positive(s.get("avg_heart_rate")))
    bio = s.get("biometrics") or {}
    _put(out, "resting_hr_bpm", _positive(bio.get("resting_bpm")))
    _put(out, "resting_hrv_ms", _positive(bio.get("resting_hrv")))
    _put(out, "sleep_hrv_ms", _positive(bio.get("hrv")))
    _put(out, "sleep_spo2_pct", _positive(bio.get("spo2")))
    _put(out, "sleep_resp_rate_brpm", _positive(bio.get("brpm")))
    return out


def _metric_entries(payload: Optional[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(m.get("type")): m for m in (payload or {}).get("metrics") or [] if isinstance(m, dict)}


def _metric_values(payload: Optional[dict[str, Any]]) -> dict[str, Optional[float]]:
    return {name: _num(m.get("value")) for name, m in _metric_entries(payload).items()}


def _distance_miles(entry: Optional[dict[str, Any]]) -> Optional[float]:
    """Step distance in miles. SensorBio reports km or miles per user; unknown unit = skip."""
    if not entry:
        return None
    factor = MILES_PER_UNIT.get(str(entry.get("unit") or "").strip().lower())
    value = _num(entry.get("value"))
    return value * factor if factor is not None and value is not None else None


def extract_steps(payload: Optional[dict[str, Any]]) -> Metrics:
    values = _metric_values(payload)
    if not values.get("Steps"):
        return {}  # zero steps all day = band not worn
    out: Metrics = {}
    _put(out, "steps", values["Steps"])
    _put(out, "step_distance_mi", _distance_miles(_metric_entries(payload).get("Distance")))
    duration_s = values.get("Duration")
    _put(out, "step_active_min", duration_s / 60 if duration_s is not None else None)
    return out


def extract_calories(payload: Optional[dict[str, Any]]) -> Metrics:
    values = _metric_values(payload)
    if not values.get("Total Calories"):
        return {}
    out: Metrics = {}
    _put(out, "total_calories", values["Total Calories"])
    _put(out, "active_calories", values.get("Active Calories"))
    _put(out, "workout_calories", values.get("Workout Calories"))
    _put(out, "resting_calories", values.get("Resting Calories"))
    _put(out, "step_calories", values.get("Step Calories"))
    return out


def _active_seconds(activity: dict[str, Any]) -> float:
    """Active time of one workout from its details (seconds). 0 when SensorBio sent none."""
    total = 0.0
    for detail in activity.get("activities") or []:
        if isinstance(detail, dict):
            total += _positive(detail.get("active_time")) or _positive(detail.get("duration")) or 0.0
    return total


def empty_activity_day() -> Metrics:
    """All activity metrics at zero: used for worn days with no recorded activity."""
    out: Metrics = {"workouts": 0.0, "workout_minutes": 0.0, "meditation_sessions": 0.0,
                    "meditation_minutes": 0.0, "spot_checks": 0.0}
    for kind in EXERCISE_TYPES.values():
        out = {**out, f"{kind}_sessions": 0.0, f"{kind}_minutes": 0.0}
    return out


def _activity_keys(name: str) -> tuple[str, ...]:
    """Which (count, minutes) metric pairs an activity adds to, by metric prefix."""
    if name == SPOT_CHECK:
        return ()
    if name == MEDITATION:
        return ("meditation",)
    kind = EXERCISE_TYPES.get(name)
    return ("workout", kind) if kind else ("workout",)  # unknown exercise: totals only


def summarise_activities(activities: Iterable[dict[str, Any]], tz_name: str) -> dict[date, Metrics]:
    """{local day: activity metrics} for days with at least one recorded activity.

    Activities carry no timezone, so tz_name decides the day. An activity without
    details still counts as a session but adds no minutes.
    """
    tz = ZoneInfo(tz_name)
    days: dict[date, Metrics] = {}
    for activity in activities:
        ts = _num(activity.get("timestamp"))
        if ts is None:
            continue
        name = str(activity.get("name") or "").strip().lower()
        day = datetime.fromtimestamp(ts / 1000, tz).date()
        totals = days.get(day, empty_activity_day())
        minutes = _active_seconds(activity) / 60
        if name == SPOT_CHECK:
            totals = {**totals, "spot_checks": totals["spot_checks"] + 1}
        for prefix in _activity_keys(name):
            count_key = "workouts" if prefix == "workout" else f"{prefix}_sessions"
            totals = {**totals, count_key: totals[count_key] + 1,
                      f"{prefix}_minutes": round(totals[f"{prefix}_minutes"] + minutes, 3)}
        days[day] = totals
    return days
