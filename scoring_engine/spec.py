"""ScoringSpec: the scoring engine's own description of a goal.

Everything in scoring_engine works from ScoringSpec, never from goal_compiler's
rule JSON. rule_adapter.py is the one place that turns rule JSON into a spec.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from DB.pacts_DB.models import RankingMode


class Direction(str, Enum):
    AT_LEAST = "at_least"  # more is better (steps, sleep hours, workouts)
    AT_MOST = "at_most"  # less is better (sleep latency, awakenings)
    CONSISTENT = "consistent"  # close to your own usual value (sleep regularity)


@dataclass(frozen=True)
class ScoringSpec:
    metric: str  # a name from DB.bioprofiles_DB.metrics.CATALOGUE
    direction: Direction
    threshold: Optional[float] = None  # daily target; for CONSISTENT, max minutes off your usual
    days_per_week: int = 7  # 7 = every day; fewer = "N qualifying days a week"
    allowed_modes: tuple[RankingMode, ...] = (RankingMode.COMPLETION,)
    default_mode: RankingMode = RankingMode.COMPLETION
    cap: Optional[float] = None  # raw values beyond this earn nothing extra
    load_cap: bool = False  # stop counting training above ~1.5x the usual weekly load
    rest_days: bool = False  # excuse low-recovery rest days (max 2 a week)

    @property
    def lower_is_better(self) -> bool:
        return self.direction is not Direction.AT_LEAST
