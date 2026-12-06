"""The ONLY code that knows goal_compiler's rule JSON format.

The format is Bilal's (goal_compiler/schema.py, `Rule`). This module reads it as plain
JSON and does not import goal_compiler, so the scoring engine never depends on it.
When the format changes, rewrite parse_rule (and its tests) and nothing else.

    {
      "status": "ok",                         # ok | unsafe_softened are scorable
      "category": "sleep", "title": "...", "summary": "...", "user_message": "",
      "conditions": [
        {"metric": "sleep_duration_min", "comparator": "at_least",
         "target_kind": "absolute", "target": 420}
      ],
      "days_required": 5,
      "period_days": 7,
      "rest_day_credit": false
    }

Engine-side choices (DECISIONS.md), not in the rule:
- every ranking mode is allowed; the pact picks one, completion by default;
- "at least" goals get a per-metric score cap (safeguards.SCORE_CAPS);
- the load cap and rest-day excuses apply only to exercise goals, whatever
  `rest_day_credit` says, because a short night lowers the recovery score.
"""
import json
from typing import Any, Optional, Union

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.pacts_DB.models import RankingMode
from scoring_engine.safeguards import score_cap
from scoring_engine.spec import Comparator, Condition, ScoringSpec, TargetKind

SCORABLE_STATUSES = frozenset({"ok", "unsafe_softened"})
TRAINING_METRICS = frozenset({
    "workouts", "workout_minutes", "step_active_min", "active_calories", "workout_calories",
    "gym_sessions", "gym_minutes", "running_sessions", "running_minutes", "cycling_sessions",
    "cycling_minutes", "walking_sessions", "walking_minutes", "yoga_sessions", "yoga_minutes",
    "pickleball_sessions", "pickleball_minutes",
})


class RuleError(ValueError):
    """The rule can't be scored. The message is safe to show to users."""


def _condition(raw: Any) -> Condition:
    if not isinstance(raw, dict):
        raise RuleError("Each condition must be an object.")
    metric = raw.get("metric")
    if metric not in CATALOGUE:
        raise RuleError(f"Unknown metric '{metric}'.")
    try:
        comparator = Comparator(raw.get("comparator"))
        kind = TargetKind(raw.get("target_kind"))
    except ValueError as exc:
        raise RuleError("Unknown comparator or target kind in rule.") from exc
    if (comparator is Comparator.WITHIN) != (kind is TargetKind.DISTANCE_FROM_BASELINE):
        raise RuleError("'within' goes only with 'distance_from_baseline'.")
    target = raw.get("target")
    if isinstance(target, bool) or not isinstance(target, (int, float)):
        raise RuleError("Condition 'target' must be a number.")
    if target < 0 or (target == 0 and kind is not TargetKind.DISTANCE_FROM_BASELINE):
        raise RuleError("Condition 'target' must be greater than 0.")
    return Condition(metric, comparator, kind, float(target))


def _whole(value: Any, field: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise RuleError(f"Rule '{field}' must be a whole number from {low} to {high}.")
    return value


def parse_rule(raw: Union[str, dict[str, Any]]) -> ScoringSpec:
    """Rule JSON (text or dict) -> ScoringSpec. Raises RuleError if it can't be scored."""
    try:
        rule = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise RuleError("Rule is not valid JSON.") from exc
    if not isinstance(rule, dict):
        raise RuleError("Rule must be a JSON object.")
    if rule.get("status") not in SCORABLE_STATUSES:
        raise RuleError("This goal can't be tracked.")
    conditions = rule.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        raise RuleError("Rule has no conditions.")

    parsed = tuple(_condition(c) for c in conditions)
    period_days = _whole(rule.get("period_days"), "period_days", 1, 31)
    days_required = _whole(rule.get("days_required"), "days_required", 1, period_days)
    primary = parsed[0]
    is_exercise = primary.metric in TRAINING_METRICS
    at_least = primary.comparator is Comparator.AT_LEAST
    absolute_target = primary.target if primary.target_kind is TargetKind.ABSOLUTE else None
    return ScoringSpec(
        conditions=parsed,
        days_required=days_required,
        period_days=period_days,
        cap=score_cap(primary.metric, absolute_target) if at_least else None,
        load_cap=is_exercise and at_least,
        rest_days=is_exercise and bool(rule.get("rest_day_credit")),
    )


def resolve_mode(spec: ScoringSpec, pact_mode: Optional[Union[RankingMode, str]]) -> RankingMode:
    """The pact's chosen ranking mode, or the default when the pact has none."""
    if pact_mode is None:
        return spec.default_mode
    mode = RankingMode(pact_mode)
    if mode not in spec.allowed_modes:
        raise RuleError(f"Ranking mode '{mode.value}' isn't allowed for this goal.")
    return mode
