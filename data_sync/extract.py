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

NON_WORKOUT_ACTIVITIES = {"spot check"}  # manual scans, not exercise
MINUTES_PER_DAY = 1440
NOON_MIN = 720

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
    _put(out, "sleep_duration_h", asleep_min / 60)
    start, end = _num(s.get("start_timestamp")), _num(s.get("end_timestamp"))
    if start is not None and end is not None and end > start:
        _put(out, "time_in_bed_h", (end - start) / 3_600_000)
    _put(out, "deep_sleep_min", _num(s.get("deep_sleep_mins")))
    _put(out, "rem_sleep_min", _num(s.get("rem_sleep_mins")))
    _put(out, "sleep_latency_min", _num(s.get("fall_asleep_mins")))
    _put(out, "awakenings", _num(s.get("arousal_count")))

    tz_offset = _num(s.get("tz_offset")) or 0.0
    onset = _local_minutes(s.get("sleep_onset") or s.get("start_timestamp"), tz_offset)
    if onset is not None:
        _put(out, "sleep_onset_min", float((onset - NOON_MIN) % MINUTES_PER_DAY))
    wake = _local_minutes(s.get("wakeup_time") or s.get("end_timestamp"), tz_offset)
    if wake is not None:
        _put(out, "wake_time_min", float(wake))

    bio = s.get("biometrics") or {}
    _put(out, "resting_hr", _positive(bio.get("resting_bpm")))
    _put(out, "resting_hrv", _positive(bio.get("resting_hrv")))
    return out


def _metric_values(payload: Optional[dict[str, Any]]) -> dict[str, Optional[float]]:
    return {str(m.get("type")): _num(m.get("value"))
            for m in (payload or {}).get("metrics") or [] if isinstance(m, dict)}


def extract_steps(payload: Optional[dict[str, Any]]) -> Metrics:
    values = _metric_values(payload)
    if not values.get("Steps"):
        return {}  # zero steps all day = band not worn
    out: Metrics = {}
    _put(out, "steps", values["Steps"])
    _put(out, "step_distance_mi", values.get("Distance"))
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
    return out


def count_workouts(activities: Iterable[dict[str, Any]], tz_name: str) -> Counter[date]:
    """Workouts per local day. Activities carry no timezone, so tz_name is used."""
    tz = ZoneInfo(tz_name)
    counts: Counter[date] = Counter()
    for activity in activities:
        ts = _num(activity.get("timestamp"))
        name = str(activity.get("name") or "").strip().lower()
        if ts is None or name in NON_WORKOUT_ACTIVITIES:
            continue
        counts[datetime.fromtimestamp(ts / 1000, tz).date()] += 1
    return counts
