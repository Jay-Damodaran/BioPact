"""What other modules (mainly goal_compiler) call. Read-only: nothing here writes.

User IDs are our own `User.id`, passed as text or int. Days end yesterday by default
(the last complete day). Results contain the user's own data only: return them to that
user, never to someone else, and never put them in logs.

    get_daily_values(user_id, days)        -> [{"date": "YYYY-MM-DD", "<metric>": number | None}]
    get_baselines(user_id)                 -> {"<metric>": usual value}
    get_low_recovery_dates(user_id, days)  -> ["YYYY-MM-DD", ...]
    preview(rule, user_id, days, mode)     -> per-day results + summary ("test on my past data")
"""
from datetime import date, timedelta
from functools import lru_cache
from typing import Any, Optional, Union

from sqlalchemy.engine import Engine

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.engine import get_engine, session_scope
from DB.pacts_DB.models import RankingMode
from scoring_engine import store
from scoring_engine.baselines import compute_baseline
from scoring_engine.rule_adapter import parse_rule, resolve_mode
from scoring_engine.run import BASELINE_LOOKBACK_DAYS, RECOVERY_METRIC, score_members, yesterday
from scoring_engine.safeguards import LOW_RECOVERY_SCORE

MAX_DAYS = 90
DEFAULT_PREVIEW_DAYS = 14
UserRef = Union[str, int]


@lru_cache(maxsize=1)
def _default_engine() -> Engine:
    return get_engine()


def _user(user_id: UserRef) -> int:
    try:
        return int(user_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("Unknown user.") from exc


def _window(days: int, as_of: Optional[date]) -> list[date]:
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days must be a whole number from 1 to {MAX_DAYS}.")
    last = as_of or yesterday()
    return [last - timedelta(days=i) for i in range(days - 1, -1, -1)]  # oldest first


def _series(engine: Optional[Engine], user: int, metrics: set[str], start: date, end: date) -> dict:
    with session_scope(engine or _default_engine()) as session:
        table = store.load_metrics(session, [user], metrics, start, end)
        return {m: dict(v) for m, v in table.get(user, {}).items()}


def get_daily_values(user_id: UserRef, days: int, *, engine: Optional[Engine] = None,
                     as_of: Optional[date] = None) -> list[dict[str, Any]]:
    """The last `days` days, oldest first: every catalogue metric, None where there's no data."""
    window = _window(days, as_of)
    series = _series(engine, _user(user_id), set(CATALOGUE), window[0], window[-1])
    return [{"date": d.isoformat(), **{m: series.get(m, {}).get(d) for m in CATALOGUE}}
            for d in window]


def get_baselines(user_id: UserRef, *, engine: Optional[Engine] = None,
                  as_of: Optional[date] = None) -> dict[str, float]:
    """{metric: usual value (median of the last 28 days)} for metrics with enough data."""
    window = _window(BASELINE_LOOKBACK_DAYS, as_of)
    series = _series(engine, _user(user_id), set(CATALOGUE), window[0], window[-1])
    out = {}
    for metric, values in series.items():
        stats = compute_baseline(values.values())
        if stats is not None:
            out[metric] = stats.center
    return out


def get_low_recovery_dates(user_id: UserRef, days: int, *, engine: Optional[Engine] = None,
                           as_of: Optional[date] = None) -> list[str]:
    """Dates in the last `days` days with a low SensorBio recovery score (rest-day candidates)."""
    window = _window(days, as_of)
    recovery = _series(engine, _user(user_id), {RECOVERY_METRIC}, window[0], window[-1])
    return [d.isoformat() for d in window
            if recovery.get(RECOVERY_METRIC, {}).get(d, LOW_RECOVERY_SCORE + 1) <= LOW_RECOVERY_SCORE]


def preview(rule: Union[str, dict[str, Any]], user_id: UserRef, days: int = DEFAULT_PREVIEW_DAYS,
            mode: Optional[Union[RankingMode, str]] = None, *, engine: Optional[Engine] = None,
            as_of: Optional[date] = None) -> dict[str, Any]:
    """Score a rule on the user's past `days` days exactly as a pact would.

    Raises RuleError (message safe to show) if the rule can't be scored.
    """
    spec = parse_rule(rule)
    ranking = resolve_mode(spec, mode)
    window = _window(days, as_of)
    with session_scope(engine or _default_engine()) as session:
        [result] = score_members(session, spec, ranking, [_user(user_id)], window)
    day_rows = [{"date": r.day.isoformat(), "value": r.raw_value, "progress": round(r.progress, 3),
                 "met": r.met, "excused": r.excused, "capped": r.capped} for r in result.days]
    return {
        "mode": ranking.value,
        "days": day_rows,
        "summary": {
            "days_met": sum(r.met for r in result.days),
            "days_with_data": sum(r.raw_value is not None for r in result.days),
            "days_excused": sum(r.excused for r in result.days),
            "days_required": spec.days_required,
            "period_days": spec.period_days,
            "total": result.total,
        },
    }
