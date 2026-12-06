"""The ONLY code that knows goal_compiler's rule JSON format.

When Bilal's real format lands, rewrite parse_rule (and its tests) and nothing else.

Draft format (version 1), proposed by Jay:
{
  "version": 1,
  "measurable": true,
  "metric": "sleep_duration_h",            # name from the metric catalogue
  "direction": "at_least",                 # at_least | at_most | consistent
  "threshold": 8,                          # daily target (consistent: max minutes off usual)
  "days_per_week": 7,                      # optional, default 7
  "ranking": {"allowed": ["completion", "improvement", "raw"], "default": "completion"},
  "cap": 9,                                # optional: values beyond this earn nothing extra
  "safeguards": {"load_cap": false, "rest_days": true}   # optional
}
"""
import json
from typing import Any, Optional, Union

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.pacts_DB.models import RankingMode
from scoring_engine.spec import Direction, ScoringSpec

# Training-type metrics get the load cap and rest-day excuses by default.
TRAINING_METRICS = frozenset({"workouts", "step_active_min", "active_calories", "workout_calories"})


class RuleError(ValueError):
    """The rule can't be scored. The message is safe to show to users."""


def _number(value: Any, field: str, positive: bool = True) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuleError(f"Rule field '{field}' must be a number.")
    if positive and value <= 0:
        raise RuleError(f"Rule field '{field}' must be greater than 0.")
    return float(value)


def _modes(ranking: dict[str, Any], has_threshold: bool) -> tuple[tuple[RankingMode, ...], RankingMode]:
    try:
        allowed = tuple(RankingMode(m) for m in ranking.get("allowed") or ["completion"])
        default = RankingMode(ranking.get("default") or allowed[0])
    except ValueError as exc:
        raise RuleError("Unknown ranking mode in rule.") from exc
    if not has_threshold:  # completion needs a target to complete
        allowed = tuple(m for m in allowed if m is not RankingMode.COMPLETION)
    if not allowed or default not in allowed:
        raise RuleError("Rule's default ranking mode isn't one it allows.")
    return allowed, default


def parse_rule(raw: Union[str, dict[str, Any]]) -> ScoringSpec:
    """Rule JSON (text or dict) -> ScoringSpec. Raises RuleError if it can't be scored."""
    try:
        rule = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise RuleError("Rule is not valid JSON.") from exc
    if not isinstance(rule, dict):
        raise RuleError("Rule must be a JSON object.")
    if rule.get("measurable") is False:
        raise RuleError("SensorBio can't measure this goal.")

    metric = rule.get("metric")
    if metric not in CATALOGUE:
        raise RuleError(f"Unknown metric '{metric}'.")
    try:
        direction = Direction(rule.get("direction", "at_least"))
    except ValueError as exc:
        raise RuleError("Rule 'direction' must be at_least, at_most or consistent.") from exc

    threshold = _number(rule.get("threshold"), "threshold")
    days_per_week = rule.get("days_per_week", 7)
    if not isinstance(days_per_week, int) or isinstance(days_per_week, bool) or not 1 <= days_per_week <= 7:
        raise RuleError("Rule 'days_per_week' must be a whole number from 1 to 7.")
    if days_per_week < 7 and threshold is None:
        raise RuleError("A days-per-week goal needs a 'threshold'.")

    allowed, default = _modes(rule.get("ranking") or {}, threshold is not None)
    safeguards = rule.get("safeguards") or {}
    return ScoringSpec(
        metric=metric,
        direction=direction,
        threshold=threshold,
        days_per_week=days_per_week,
        allowed_modes=allowed,
        default_mode=default,
        cap=_number(rule.get("cap"), "cap"),
        load_cap=bool(safeguards.get("load_cap", metric in TRAINING_METRICS)),
        # Rest-day excuses only suit exercise: for sleep, a short night lowers the
        # recovery score and would excuse itself.
        rest_days=bool(safeguards.get("rest_days", metric in TRAINING_METRICS)),
    )


def resolve_mode(spec: ScoringSpec, pact_mode: Optional[Union[RankingMode, str]]) -> RankingMode:
    """The pact's chosen ranking mode, or the rule's default when the pact has none."""
    if pact_mode is None:
        return spec.default_mode
    mode = RankingMode(pact_mode)
    if mode not in spec.allowed_modes:
        raise RuleError(f"Ranking mode '{mode.value}' isn't allowed for this goal.")
    return mode
