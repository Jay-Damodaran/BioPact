"""Metric catalogue: every metric name that can appear in DailyMetric.metric.

data_sync writes these names; scoring_engine and goal_compiler read them. Goal rules
should only reference names in CATALOGUE. `private=True` metrics (heart rate, HRV,
recovery) must never be shown raw to another person.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class MetricInfo:
    name: str
    unit: str
    description: str
    private: bool = False


_METRICS = (
    # Movement (/v1/step/details)
    MetricInfo("steps", "count", "Steps in the day"),
    MetricInfo("step_distance_mi", "miles", "Distance covered by steps (converted from km where needed)"),
    MetricInfo("step_active_min", "minutes", "Time spent stepping"),
    # Energy (/v1/calorie/details)
    MetricInfo("total_calories", "kcal", "Total calories burned"),
    MetricInfo("active_calories", "kcal", "Calories from activity"),
    MetricInfo("workout_calories", "kcal", "Calories from workouts"),
    MetricInfo("resting_calories", "kcal", "Calories burned at rest"),
    MetricInfo("step_calories", "kcal", "Calories from steps"),
    # Workouts (/v1/activities)
    MetricInfo("workouts", "count",
               "Recorded exercise sessions that started that day (all exercise types)"),
    MetricInfo("workout_minutes", "minutes",
               "Active time (pauses excluded) of exercise sessions that started that day"),
    MetricInfo("meditation_sessions", "count", "Recorded meditation sessions that day"),
    MetricInfo("meditation_minutes", "minutes", "Active time of meditation sessions that day"),
    MetricInfo("spot_checks", "count", "Manual spot-check measurements taken that day"),
    # Sleep (/v1/sleep): the main (longest) sleep that ended on that morning
    MetricInfo("sleep_duration_min", "minutes", "Time asleep (light + deep + REM)"),
    MetricInfo("time_in_bed_min", "minutes", "Time from getting into bed to getting up"),
    MetricInfo("awake_time_min", "minutes", "Time awake after falling asleep"),
    MetricInfo("sleep_efficiency_pct", "percent",
               "Time asleep as a percent of the time from falling asleep to waking up"),
    MetricInfo("light_sleep_min", "minutes", "Light sleep"),
    MetricInfo("deep_sleep_min", "minutes", "Deep sleep"),
    MetricInfo("rem_sleep_min", "minutes", "REM sleep"),
    MetricInfo("sleep_latency_min", "minutes", "Time taken to fall asleep"),
    MetricInfo("awakenings", "count", "Times woken during the night"),
    MetricInfo("sleep_onset_min", "minutes after 12:00",
               "Local time asleep, as minutes after noon (23:30 = 690, 01:00 = 780)"),
    MetricInfo("wake_time_min", "minutes after 00:00", "Local wake-up time"),
    MetricInfo("sleep_midpoint_min", "minutes after 12:00",
               "Halfway between falling asleep and waking up, as minutes after noon (03:00 = 900)"),
    # Body (/v1/sleep biometrics), private
    MetricInfo("resting_hr_bpm", "bpm", "Resting heart rate", private=True),
    MetricInfo("resting_hrv_ms", "ms", "Resting heart rate variability", private=True),
    MetricInfo("sleep_avg_hr_bpm", "bpm", "Average heart rate during sleep", private=True),
    MetricInfo("sleep_hrv_ms", "ms", "Heart rate variability during sleep", private=True),
    MetricInfo("sleep_spo2_pct", "percent", "Blood oxygen during sleep", private=True),
    MetricInfo("sleep_resp_rate_brpm", "breaths/min", "Breathing rate during sleep", private=True),
    # SensorBio scores (/v1/scores), 0-100
    MetricInfo("sleep_score", "0-100", "SensorBio sleep score"),
    MetricInfo("activity_score", "0-100", "SensorBio activity score"),
    MetricInfo("recovery_score", "0-100", "SensorBio recovery score", private=True),
)

# Per exercise type, from /v1/activities (names must match data_sync.extract.EXERCISE_TYPES)
_EXERCISE_LABELS = {"gym": "gym workout", "running": "running", "cycling": "cycling",
                    "walking": "walking", "yoga": "yoga", "pickleball": "pickleball"}
_PER_TYPE = tuple(
    metric for kind, label in _EXERCISE_LABELS.items() for metric in (
        MetricInfo(f"{kind}_sessions", "count", f"Recorded {label} sessions that day"),
        MetricInfo(f"{kind}_minutes", "minutes", f"Active time of {label} sessions that day"),
    )
)

CATALOGUE: dict[str, MetricInfo] = {m.name: m for m in (*_METRICS, *_PER_TYPE)}
