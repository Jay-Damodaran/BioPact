import json

import pytest

from DB.pacts_DB.models import RankingMode
from scoring_engine.rule_adapter import RuleError, parse_rule, resolve_mode
from scoring_engine.spec import ALL_MODES, Comparator, TargetKind
from scoring_engine.tests.helpers import cond, rule

# Bilal's seed rule "Sleep 7 to 9 hours a night" (goal_compiler/agent/seed_rules.json)
SEVEN_TO_NINE = rule(cond("sleep_duration_min", "at_least", 420), cond("sleep_duration_min", "at_most", 540),
                     days_required=5)


def test_parses_bilals_seed_rule_from_text():
    spec = parse_rule(json.dumps(SEVEN_TO_NINE))
    assert [(c.metric, c.comparator, c.target) for c in spec.conditions] == [
        ("sleep_duration_min", Comparator.AT_LEAST, 420), ("sleep_duration_min", Comparator.AT_MOST, 540)]
    assert (spec.days_required, spec.period_days, spec.every_day) == (5, 7, False)
    assert spec.metrics == ("sleep_duration_min",)
    assert spec.allowed_modes == ALL_MODES and spec.default_mode is RankingMode.COMPLETION
    assert not spec.load_cap and not spec.rest_days


def test_relative_targets():
    spec = parse_rule(rule(cond("steps", "at_least", 110, "percent_of_baseline"),
                           cond("sleep_midpoint_min", "within", 45, "distance_from_baseline")))
    assert spec.conditions[0].target_kind is TargetKind.PERCENT_OF_BASELINE
    assert spec.conditions[1].comparator is Comparator.WITHIN
    assert spec.metrics == ("steps", "sleep_midpoint_min")


def test_exercise_goal_gets_load_cap_and_rest_days():
    spec = parse_rule(rule(cond("workout_minutes", "at_least", 30), days_required=4, rest_day_credit=True))
    assert spec.load_cap and spec.rest_days


def test_rest_day_credit_ignored_for_sleep_and_steps():
    for metric in ("sleep_duration_min", "steps"):
        spec = parse_rule(rule(cond(metric, "at_least", 100), rest_day_credit=True))
        assert not spec.rest_days and not spec.load_cap


def test_unsafe_softened_is_scorable():
    assert parse_rule(rule(cond("steps", "at_least", 8000), status="unsafe_softened"))


@pytest.mark.parametrize("bad, message", [
    ("not json", "valid JSON"),
    ([1, 2], "JSON object"),
    (rule(cond("steps"), status="not_measurable"), "can't be tracked"),
    (rule(cond("steps"), status="unsafe_refused"), "can't be tracked"),
    (rule(), "no conditions"),
    (rule("steps"), "must be an object"),
    (rule(cond("happiness")), "Unknown metric"),
    (rule(cond("steps", "sideways")), "Unknown comparator"),
    (rule(cond("steps", "within", 5, "absolute")), "'within' goes only"),
    (rule(cond("steps", "at_least", 5, "distance_from_baseline")), "'within' goes only"),
    (rule(cond("steps", "at_least", "lots")), "must be a number"),
    (rule(cond("steps", "at_least", 0)), "greater than 0"),
    (rule(cond("steps"), days_required=8, period_days=7), "days_required"),
    (rule(cond("steps"), period_days=0), "period_days"),
])
def test_invalid_rules_raise(bad, message):
    with pytest.raises(RuleError, match=message):
        parse_rule(bad)


def test_within_allows_zero_distance():
    assert parse_rule(rule(cond("wake_time_min", "within", 0, "distance_from_baseline")))


def test_resolve_mode():
    spec = parse_rule(SEVEN_TO_NINE)
    assert resolve_mode(spec, None) is RankingMode.COMPLETION
    assert resolve_mode(spec, "improvement") is RankingMode.IMPROVEMENT
    with pytest.raises(ValueError):
        resolve_mode(spec, "fastest")


def test_at_least_goals_get_default_cap_never_below_target():
    assert parse_rule(rule(cond("steps", "at_least", 10000))).cap == 25000
    assert parse_rule(rule(cond("steps", "at_least", 30000))).cap == 30000
    assert parse_rule(rule(cond("steps", "at_least", 110, "percent_of_baseline"))).cap == 25000
    assert parse_rule(SEVEN_TO_NINE).cap == 540
    assert parse_rule(rule(cond("sleep_latency_min", "at_most", 15))).cap is None
    assert parse_rule(rule(cond("sleep_score", "at_least", 80))).cap is None  # already 0-100
