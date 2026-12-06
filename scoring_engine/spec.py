"""ScoringSpec: the scoring engine's own description of a goal.

Everything in scoring_engine works from ScoringSpec, never from goal_compiler's
rule JSON. rule_adapter.py is the one place that turns rule JSON into a spec.

A day succeeds when every condition holds. The first condition's metric is the
"primary" one: improvement and raw ranking, caps and the load cap use it.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from DB.pacts_DB.models import RankingMode


class Comparator(str, Enum):
    AT_LEAST = "at_least"  # value >= target
    AT_MOST = "at_most"  # value <= target
    WITHIN = "within"  # |value - normal| <= target


class TargetKind(str, Enum):
    ABSOLUTE = "absolute"  # target in the metric's unit
    PERCENT_OF_BASELINE = "percent_of_baseline"  # target % of the person's normal (110 = 10% above)
    DISTANCE_FROM_BASELINE = "distance_from_baseline"  # allowed distance from normal (WITHIN only)


@dataclass(frozen=True)
class Condition:
    metric: str  # a name from DB.bioprofiles_DB.metrics.CATALOGUE
    comparator: Comparator
    target_kind: TargetKind
    target: float

    @property
    def lower_is_better(self) -> bool:
        """AT_MOST: smaller values are better. WITHIN: smaller distance from normal is better."""
        return self.comparator is not Comparator.AT_LEAST


ALL_MODES = (RankingMode.COMPLETION, RankingMode.IMPROVEMENT, RankingMode.RAW)


@dataclass(frozen=True)
class ScoringSpec:
    conditions: tuple[Condition, ...]
    days_required: int = 7  # successful days needed per period...
    period_days: int = 7  # ...of this many days
    allowed_modes: tuple[RankingMode, ...] = ALL_MODES
    default_mode: RankingMode = RankingMode.COMPLETION
    cap: Optional[float] = None  # primary values beyond this earn nothing extra
    load_cap: bool = False  # stop counting training above ~1.5x the usual weekly load
    rest_days: bool = False  # excuse low-recovery rest days (max 2 a week)

    @property
    def primary(self) -> Condition:
        return self.conditions[0]

    @property
    def metrics(self) -> tuple[str, ...]:
        """Every metric the rule uses, primary first, no repeats."""
        return tuple(dict.fromkeys(c.metric for c in self.conditions))

    @property
    def lower_is_better(self) -> bool:
        return self.primary.lower_is_better

    @property
    def every_day(self) -> bool:
        """True when every day counts (partial credit); False for "N days a week" goals."""
        return self.days_required >= self.period_days
