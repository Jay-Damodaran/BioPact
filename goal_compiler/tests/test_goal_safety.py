import json

import pytest
from goal_helpers import make_rule

from DB.bioprofiles_DB.metrics import CATALOGUE as DATA_CATALOGUE
from goal_compiler.catalogue import GOAL_METRICS, default_catalogue
from goal_compiler.safety import LIMITS, check_rule, precheck_goal
from goal_compiler.schema import Rule
from goal_compiler.service import SEED_FILE

CAT = default_catalogue()


def test_every_goal_metric_is_collected_and_has_limits():
    assert set(GOAL_METRICS) <= set(DATA_CATALOGUE)  # Jay's catalogue has every one
    assert {m.id for m in CAT.metrics} == set(GOAL_METRICS) == set(LIMITS)


def test_no_calorie_goals_and_private_metrics_not_shareable():
    assert not any("calorie" in m.id for m in CAT.metrics)
    private = {m.id for m in CAT.metrics if not m.shareable}
    assert {"recovery_score", "resting_hr_bpm", "resting_hrv_ms"} <= private


def test_seed_rules_pass_without_changes():
    for item in json.loads(SEED_FILE.read_text())["rules"]:
        _, issues = check_rule(Rule.model_validate(item["rule"]), CAT)
        assert issues == [], item["goal_text"]


def test_unknown_metric_is_structural():
    _, issues = check_rule(make_rule(metric="calories"), CAT)
    assert [i.kind for i in issues] == ["structural"]


def test_disallowed_pair_is_structural():
    rule = make_rule(metric="resting_hrv_ms", kind="absolute", target=60, category="stress", rest=False)
    _, issues = check_rule(rule, CAT)
    assert issues[0].kind == "structural"


@pytest.mark.parametrize("metric", ["workout_minutes", "meditation_minutes", "running_minutes", "yoga_minutes"])
def test_no_percent_of_normal_for_some_days_activities(metric):
    # their normal (median day) is 0 for most people, so "% of normal" means nothing
    _, issues = check_rule(make_rule(metric=metric, kind="percent_of_baseline", target=120), CAT)
    assert [i.kind for i in issues] == ["structural"]
    assert ("at_least", "percent_of_baseline") in LIMITS["steps"]  # daily metrics keep it


def test_out_of_range_target_is_softened():
    rule = make_rule(metric="sleep_duration_min", comparator="at_most", kind="absolute", target=300,
                     category="sleep", rest=False)
    fixed, issues = check_rule(rule, CAT)
    assert fixed.conditions[0].target == 480
    assert fixed.status == "unsafe_softened"
    assert "keep it healthy" in fixed.user_message
    assert issues[0].kind == "softened"


def test_exercise_goals_always_allow_rest():
    rule = make_rule(metric="workout_minutes", kind="absolute", target=20, days_required=7, rest=False)
    fixed, _ = check_rule(rule, CAT)
    assert fixed.rest_day_credit is True
    assert fixed.days_required == 6


def test_rest_days_only_for_exercise():
    fixed, issues = check_rule(make_rule(metric="steps", rest=True, days_required=7), CAT)
    assert fixed.rest_day_credit is False and fixed.days_required == 7 and issues == []


def test_untrackable_rules_lose_conditions():
    rule = make_rule(status="not_measurable")
    fixed, issues = check_rule(rule, CAT)
    assert fixed.conditions == [] and issues == []


@pytest.mark.parametrize("goal", [
    "lose 10 pounds by christmas", "I want to try intermittent fasting", "eat less junk",
    "pull an all-nighter for finals", "sleep 4 hours a night", "burn more calories",
])
def test_precheck_refuses_harmful_goals(goal):
    assert precheck_goal(goal)


@pytest.mark.parametrize("goal", [
    "walk fast every morning", "eat breakfast before my run? no, just run more", "go to bed earlier",
    "run faster", "sleep 8 hours",
])
def test_precheck_allows_normal_goals(goal):
    assert precheck_goal(goal) is None


def test_precheck_crisis_message():
    assert "988" in precheck_goal("I keep wanting to hurt myself")
