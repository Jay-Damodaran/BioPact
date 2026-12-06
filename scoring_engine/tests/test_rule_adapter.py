import json

import pytest

from DB.pacts_DB.models import RankingMode
from scoring_engine.rule_adapter import RuleError, parse_rule, resolve_mode
from scoring_engine.spec import Direction

SLEEP_RULE = {
    "version": 1, "measurable": True, "metric": "sleep_duration_h", "direction": "at_least",
    "threshold": 8, "ranking": {"allowed": ["completion", "improvement", "raw"], "default": "completion"},
    "cap": 9, "safeguards": {"load_cap": False, "rest_days": True},
}


def test_parses_full_rule_from_text():
    spec = parse_rule(json.dumps(SLEEP_RULE))
    assert (spec.metric, spec.direction, spec.threshold, spec.cap) == ("sleep_duration_h", Direction.AT_LEAST, 8, 9)
    assert spec.allowed_modes == (RankingMode.COMPLETION, RankingMode.IMPROVEMENT, RankingMode.RAW)
    assert spec.rest_days and not spec.load_cap and spec.days_per_week == 7


def test_defaults_for_minimal_rule():
    spec = parse_rule({"metric": "workouts", "threshold": 1, "days_per_week": 4})
    assert spec.direction is Direction.AT_LEAST and spec.default_mode is RankingMode.COMPLETION
    assert spec.load_cap  # training metric
    assert spec.rest_days


def test_rest_days_default_only_for_training_metrics():
    sleep = parse_rule({"metric": "sleep_duration_h", "threshold": 7.5})
    steps = parse_rule({"metric": "steps", "threshold": 10000})
    assert not sleep.rest_days and not steps.rest_days and not sleep.load_cap
    assert parse_rule({"metric": "sleep_duration_h", "threshold": 7.5,
                       "safeguards": {"rest_days": True}}).rest_days  # explicit opt-in


def test_completion_dropped_without_threshold():
    spec = parse_rule({"metric": "steps", "ranking": {"allowed": ["completion", "raw"], "default": "raw"}})
    assert spec.allowed_modes == (RankingMode.RAW,)


@pytest.mark.parametrize("rule, message", [
    ("not json", "valid JSON"),
    ([1, 2], "JSON object"),
    ({"metric": "steps", "measurable": False}, "can't measure"),
    ({"metric": "happiness"}, "Unknown metric"),
    ({"metric": "steps", "direction": "sideways", "threshold": 1}, "direction"),
    ({"metric": "steps", "threshold": -5}, "greater than 0"),
    ({"metric": "steps", "threshold": "lots"}, "number"),
    ({"metric": "steps", "threshold": 1, "days_per_week": 9}, "1 to 7"),
    ({"metric": "workouts", "days_per_week": 3}, "needs a 'threshold'"),
    ({"metric": "steps", "threshold": 1, "ranking": {"allowed": ["fastest"]}}, "Unknown ranking"),
    ({"metric": "steps", "ranking": {"allowed": ["completion"]}}, "default ranking"),
])
def test_invalid_rules_raise(rule, message):
    with pytest.raises(RuleError, match=message):
        parse_rule(rule)


def test_resolve_mode():
    spec = parse_rule(SLEEP_RULE)
    assert resolve_mode(spec, None) is RankingMode.COMPLETION
    assert resolve_mode(spec, "improvement") is RankingMode.IMPROVEMENT
    narrow = parse_rule({**SLEEP_RULE, "ranking": {"allowed": ["completion"]}})
    with pytest.raises(RuleError, match="isn't allowed"):
        resolve_mode(narrow, RankingMode.RAW)
