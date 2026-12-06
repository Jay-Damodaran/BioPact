"""A person's normal level for a metric: robust center and day-to-day spread.

Median and scaled MAD (median absolute deviation) instead of mean and SD, so one
odd day (a marathon, a night with no band) barely moves the baseline.
"""
import statistics
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Optional

MAD_TO_SD = 1.4826  # scales MAD to match SD for normally distributed data
MIN_BASELINE_DAYS = 3
MIN_RELATIVE_SPREAD = 0.05  # spread is at least 5% of the center...
MIN_SPREAD = 1e-3  # ...and never zero, so z-scores stay finite


@dataclass(frozen=True)
class BaselineStats:
    center: float
    spread: float
    n_days: int


def compute_baseline(values: Iterable[float]) -> Optional[BaselineStats]:
    """None when there are fewer than MIN_BASELINE_DAYS values."""
    vals = [float(v) for v in values]
    if len(vals) < MIN_BASELINE_DAYS:
        return None
    center = statistics.median(vals)
    mad = statistics.median(abs(v - center) for v in vals) * MAD_TO_SD
    spread = max(mad or statistics.pstdev(vals), MIN_RELATIVE_SPREAD * abs(center), MIN_SPREAD)
    return BaselineStats(center=center, spread=spread, n_days=len(vals))
