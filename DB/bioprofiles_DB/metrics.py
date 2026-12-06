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
    MetricInfo("step_distance_mi", "miles", "Distance covered by steps"),
    MetricInfo("step_active_min", "minutes", "Time spent stepping"),
    # Energy (/v1/calorie/details)
    MetricInfo("total_calories", "kcal", "Total calories burned"),
    MetricInfo("active_calories", "kcal", "Calories from activity"),
    MetricInfo("workout_calories", "kcal", "Calories from workouts"),
    # Workouts (/v1/activities)
    MetricInfo("workouts", "count", "Logged workouts that day (manual spot checks excluded)"),
    # Sleep (/v1/sleep), for the night ending on that morning
    MetricInfo("sleep_duration_h", "hours", "Time asleep (light + deep + REM)"),
    MetricInfo("time_in_bed_h", "hours", "Time from getting into bed to getting up"),
    MetricInfo("deep_sleep_min", "minutes", "Deep sleep"),
    MetricInfo("rem_sleep_min", "minutes", "REM sleep"),
    MetricInfo("sleep_latency_min", "minutes", "Time taken to fall asleep"),
    MetricInfo("awakenings", "count", "Times woken during the night"),
    MetricInfo("sleep_onset_min", "minutes after 12:00",
               "Local time asleep, as minutes after noon (23:30 = 690, 01:00 = 780)"),
    MetricInfo("wake_time_min", "minutes after 00:00", "Local wake-up time"),
    # Body (/v1/sleep biometrics), private
    MetricInfo("resting_hr", "bpm", "Resting heart rate", private=True),
    MetricInfo("resting_hrv", "ms", "Resting heart rate variability", private=True),
    # SensorBio scores (/v1/scores), 0-100
    MetricInfo("sleep_score", "0-100", "SensorBio sleep score"),
    MetricInfo("activity_score", "0-100", "SensorBio activity score"),
    MetricInfo("recovery_score", "0-100", "SensorBio recovery score", private=True),
)

CATALOGUE: dict[str, MetricInfo] = {m.name: m for m in _METRICS}
