"""The metrics the goal compiler may build a rule on.

Which metrics exist is Jay's catalogue, `DB/bioprofiles_DB/metrics.py` (built from the
live SensorBio API): names, units, descriptions, and which ones are private. This module
picks the metrics a goal can use and adds what the compiler needs on top: a label, a
category and which way is better. Every metric here also needs safe ranges in
`safety.LIMITS`.

Left out on purpose: calories (BioPact sets no eating or weight goals), the private sleep
vitals (SpO2, breathing rate, heart rate and HRV during sleep), which read as medical,
and housekeeping counts such as spot checks.
"""
from functools import lru_cache
from typing import Dict, List, Optional

from pydantic import BaseModel

from DB.bioprofiles_DB.metrics import CATALOGUE as DATA_CATALOGUE

HIGHER, LOWER, CONSISTENT = "higher_is_better", "lower_is_better", "consistency"

# metric -> (label, category, direction)
GOAL_METRICS: Dict[str, tuple] = {
    # sleep
    "sleep_duration_min": ("Sleep duration", "sleep", HIGHER),
    "sleep_onset_min": ("Bedtime (falling asleep)", "sleep", CONSISTENT),
    "wake_time_min": ("Wake-up time", "sleep", CONSISTENT),
    "sleep_midpoint_min": ("Sleep midpoint", "sleep", CONSISTENT),
    "sleep_latency_min": ("Time to fall asleep", "sleep", LOWER),
    "awake_time_min": ("Time awake in the night", "sleep", LOWER),
    "awakenings": ("Times woken in the night", "sleep", LOWER),
    "deep_sleep_min": ("Deep sleep", "sleep", HIGHER),
    "rem_sleep_min": ("REM sleep", "sleep", HIGHER),
    "sleep_efficiency_pct": ("Sleep efficiency", "sleep", HIGHER),
    "sleep_score": ("Sleep score", "sleep", HIGHER),
    # movement
    "steps": ("Steps", "movement", HIGHER),
    "step_active_min": ("Active minutes", "movement", HIGHER),
    "workouts": ("Workouts", "movement", HIGHER),
    "workout_minutes": ("Workout minutes", "movement", HIGHER),
    "activity_score": ("Activity score", "movement", HIGHER),
    **{f"{kind}_sessions": (f"{label} sessions", "movement", HIGHER) for kind, label in (
        ("gym", "Gym"), ("running", "Running"), ("cycling", "Cycling"), ("walking", "Walking"),
        ("yoga", "Yoga"), ("pickleball", "Pickleball"))},
    **{f"{kind}_minutes": (f"{label} minutes", "movement", HIGHER) for kind, label in (
        ("gym", "Gym"), ("running", "Running"), ("cycling", "Cycling"), ("walking", "Walking"),
        ("yoga", "Yoga"), ("pickleball", "Pickleball"))},
    # recovery and stress
    "recovery_score": ("Recovery score", "recovery", HIGHER),
    "resting_hr_bpm": ("Resting heart rate", "recovery", LOWER),
    "resting_hrv_ms": ("Resting heart-rate variability", "stress", HIGHER),
    "meditation_sessions": ("Meditation sessions", "stress", HIGHER),
    "meditation_minutes": ("Meditation minutes", "stress", HIGHER),
}


class Metric(BaseModel):
    id: str
    label: str
    unit: str
    category: str
    direction: str  # higher_is_better | lower_is_better | consistency
    shareable: bool  # False = private in Jay's catalogue: never shown raw to other people
    description: str


class Catalogue(BaseModel):
    metrics: List[Metric]

    def by_id(self) -> Dict[str, Metric]:
        return {m.id: m for m in self.metrics}

    def get(self, metric_id: str) -> Optional[Metric]:
        return self.by_id().get(metric_id)

    def for_prompt(self) -> str:
        return "\n".join(
            f"- {m.id} ({m.category}; unit: {m.unit}; {m.direction.replace('_', ' ')}): {m.description}"
            for m in self.metrics
        )


def load_catalogue() -> Catalogue:
    """Goal metrics that Jay's catalogue has, in GOAL_METRICS order."""
    metrics = []
    for metric_id, (label, category, direction) in GOAL_METRICS.items():
        info = DATA_CATALOGUE.get(metric_id)
        if info is None:  # not collected (any more): rules can't use it
            continue
        metrics.append(Metric(id=metric_id, label=label, unit=info.unit, category=category,
                              direction=direction, shareable=not info.private,
                              description=info.description))
    return Catalogue(metrics=metrics)


@lru_cache(maxsize=1)
def default_catalogue() -> Catalogue:
    return load_catalogue()
