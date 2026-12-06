from datetime import date, timedelta

import pytest

from DB.pacts_DB.models import RankingMode
from scoring_engine.daily import IMPROVEMENT_CAP_SD, MISSING_DAY_IMPROVEMENT, score_member
from scoring_engine.ranking import lower_total_wins, rank_members
from scoring_engine.spec import TargetKind
from scoring_engine.tests.helpers import at_least, at_most, spec, within

START = date(2026, 12, 7)  # Monday
WEEK = [START + timedelta(days=i) for i in range(7)]
HISTORY_DAYS = [START - timedelta(days=i) for i in range(1, 15)]

SLEEP = spec(at_least("sleep_duration_min", 480), cap=540)
SEVEN_TO_NINE = spec(at_least("sleep_duration_min", 420), at_most("sleep_duration_min", 540))
GYM_4X = spec(at_least("workouts", 1), days_required=4)
STEPS = spec(at_least("steps", 10000))


def score(s, mode, values, history=None, recovery=None, user_id=1):
    """values/history: either {day: v} for the primary metric, or {metric: {day: v}}."""
    def by_metric(series):
        series = series or {}
        return series if all(isinstance(k, str) for k in series) else {s.primary.metric: series}
    return score_member(s, mode, user_id, WEEK, by_metric(values), by_metric(history), recovery or {})


def test_completion_partial_credit_for_every_day_goal():
    result = score(SLEEP, RankingMode.COMPLETION, {d: 420.0 for d in WEEK})
    assert result.total == pytest.approx(7 / 8)
    assert all(r.progress == pytest.approx(7 / 8) and not r.met for r in result.days)


def test_completion_capped_at_100_percent():
    assert score(SLEEP, RankingMode.COMPLETION, {d: 600.0 for d in WEEK}).total == 1.0


def test_range_goal_needs_both_conditions():
    values = {d: 480.0 for d in WEEK}
    values[WEEK[0]] = 660.0  # 11 h: misses "at most 9 h"
    result = score(SEVEN_TO_NINE, RankingMode.COMPLETION, values)
    assert not result.days[0].met and result.days[0].progress == pytest.approx(540 / 660)
    assert all(r.met for r in result.days[1:])


def test_days_per_period_goal_counts_qualifying_days():
    values = {d: (1.0 if i in (0, 2, 4) else 0.0) for i, d in enumerate(WEEK)}  # 3 of 4
    assert score(GYM_4X, RankingMode.COMPLETION, values).total == pytest.approx(0.75)


def test_gym_3x_vs_4x_compared_by_completion():
    gym_3x = spec(at_least("workouts", 1), days_required=3)
    three = {d: (1.0 if i in (0, 2, 4) else 0.0) for i, d in enumerate(WEEK)}
    assert score(gym_3x, RankingMode.COMPLETION, three).total == 1.0
    assert score(GYM_4X, RankingMode.COMPLETION, three).total == pytest.approx(0.75)


def test_missing_days_score_zero_in_completion():
    assert score(SLEEP, RankingMode.COMPLETION, {d: 480.0 for d in WEEK[:3]}).total == pytest.approx(3 / 7)


def test_excused_rest_day_shrinks_target_not_rewarded():
    gym = spec(at_least("workout_minutes", 30), rest_days=True)
    values = {d: 45.0 for d in WEEK}
    values[WEEK[2]] = 0.0  # rested on a low-recovery day
    result = score(gym, RankingMode.COMPLETION, values, recovery={WEEK[2]: 20})
    assert result.total == 1.0  # 6 of 6 required days met
    assert result.days[2].excused and result.days[2].points == 0.0


def test_no_excuse_when_rest_days_off():
    values = {d: 480.0 for d in WEEK}
    values[WEEK[2]] = 300.0
    result = score(SLEEP, RankingMode.COMPLETION, values, recovery={WEEK[2]: 20})
    assert not any(r.excused for r in result.days) and result.total < 1.0


def test_score_cap_on_raw():
    result = score(SLEEP, RankingMode.RAW, {d: 720.0 for d in WEEK})
    assert result.total == 540.0 and all(r.capped for r in result.days)


def test_percent_of_baseline_target():
    goal = spec(at_least("steps", 110, TargetKind.PERCENT_OF_BASELINE))
    history = {d: 8000.0 for d in HISTORY_DAYS}
    result = score(goal, RankingMode.COMPLETION, {d: 8800.0 for d in WEEK}, history)
    assert result.total == 1.0  # 8800 = 110% of 8000
    assert score(goal, RankingMode.COMPLETION, {d: 8000.0 for d in WEEK}, history).total == pytest.approx(1 / 1.1)


def test_improvement_vs_own_baseline_lets_beginner_win():
    beginner_hist = {d: 4000.0 + (i % 3) * 200 for i, d in enumerate(HISTORY_DAYS)}
    pro_hist = {d: 20000.0 + (i % 3) * 1000 for i, d in enumerate(HISTORY_DAYS)}
    beginner = score(STEPS, RankingMode.IMPROVEMENT, {d: 5000.0 for d in WEEK}, beginner_hist, user_id=1)
    pro = score(STEPS, RankingMode.IMPROVEMENT, {d: 20500.0 for d in WEEK}, pro_hist, user_id=2)
    assert beginner.total > pro.total
    assert rank_members([pro, beginner], lower_wins=False) == {1: 1, 2: 2}


def test_improvement_capped_at_two_sd():
    hist = {d: 5000.0 + (i % 2) * 100 for i, d in enumerate(HISTORY_DAYS)}
    assert score(STEPS, RankingMode.IMPROVEMENT, {d: 90000.0 for d in WEEK}, hist).total == IMPROVEMENT_CAP_SD


def test_improvement_missing_day_penalised_and_no_baseline_is_neutral():
    hist = {d: 5000.0 + (i % 2) * 100 for i, d in enumerate(HISTORY_DAYS)}
    assert score(STEPS, RankingMode.IMPROVEMENT, {}, hist).total == MISSING_DAY_IMPROVEMENT
    one_day = score(STEPS, RankingMode.IMPROVEMENT, {WEEK[0]: 9000.0})  # no baseline at all
    assert one_day.days[0].points == 0.0


def test_lower_is_better_completion_and_raw():
    latency = spec(at_most("sleep_latency_min", 15))
    assert score(latency, RankingMode.COMPLETION, {d: 30.0 for d in WEEK}).total == pytest.approx(0.5)
    fast = score(latency, RankingMode.RAW, {WEEK[0]: 10.0}, user_id=1)  # missing days excluded
    slow = score(latency, RankingMode.RAW, {d: 20.0 for d in WEEK}, user_id=2)
    assert fast.total == 10.0
    assert rank_members([slow, fast], lower_total_wins(latency, RankingMode.RAW)) == {1: 1, 2: 2}


def test_within_scores_distance_from_usual():
    regular = spec(within("sleep_midpoint_min", 30))
    hist = {d: 900.0 for d in HISTORY_DAYS}  # usual midpoint 03:00
    values = {d: 900.0 + (60 if i == 0 else 10) for i, d in enumerate(WEEK)}  # one night 1 h late
    result = score(regular, RankingMode.COMPLETION, values, hist)
    assert result.days[0].progress == pytest.approx(0.5)  # 60 off, allowance 30
    assert result.days[1].met
    assert result.days[0].raw_value == 60.0  # stored as distance from usual


def test_within_without_any_baseline_counts_as_no_data():
    regular = spec(within("sleep_midpoint_min", 30))
    result = score(regular, RankingMode.COMPLETION, {WEEK[0]: 900.0})  # 1 day: no baseline possible
    assert result.days[0].raw_value is None and result.total == 0.0


def test_multi_metric_goal_needs_every_metric():
    both = spec(at_least("steps", 8000), at_least("sleep_duration_min", 420))
    values = {"steps": {d: 9000.0 for d in WEEK}, "sleep_duration_min": {d: 450.0 for d in WEEK[:5]}}
    result = score(both, RankingMode.COMPLETION, values)
    assert [r.met for r in result.days] == [True] * 5 + [False] * 2
    assert result.days[6].raw_value is None  # no sleep data that night


def test_load_cap_marks_capped_days():
    training = spec(at_least("workouts", 1), load_cap=True)
    hist = {START - timedelta(days=i): 1.0 for i in range(1, 29)}
    result = score(training, RankingMode.RAW, {d: 4.0 for d in WEEK}, hist)
    assert any(r.capped for r in result.days) and result.total < 4.0


def test_ranking_ties_and_missing_totals():
    def member(uid, total):
        return type("R", (), {"user_id": uid, "total": total})()
    ranks = rank_members([member(1, 0.5), member(2, 0.9), member(3, 0.9), member(4, None)], lower_wins=False)
    assert ranks == {2: 1, 3: 1, 1: 3, 4: 4}


def test_cap_never_below_a_relative_target():
    goal = spec(at_least("steps", 150, TargetKind.PERCENT_OF_BASELINE), cap=25000)
    history = {d: 20000.0 for d in HISTORY_DAYS}  # target 30000 > cap
    result = score(goal, RankingMode.COMPLETION, {d: 30000.0 for d in WEEK}, history)
    assert result.total == 1.0 and not any(r.capped for r in result.days)


def test_load_cap_off_in_completion_and_never_blocks_the_goal():
    training = spec(at_least("workouts", 1), days_required=4, load_cap=True)
    hist = {START - timedelta(days=i): (1.0 if i % 7 in (1, 4) else 0.0) for i in range(1, 29)}  # 2 a week
    four = {d: (1.0 if i in (0, 2, 4, 6) else 0.0) for i, d in enumerate(WEEK)}
    assert score(training, RankingMode.COMPLETION, four, hist).total == 1.0
    assert not any(r.capped for r in score(training, RankingMode.RAW, four, hist).days)
    assert any(r.capped for r in score(training, RankingMode.RAW, {d: 2.0 for d in WEEK}, hist).days)


def test_percent_of_a_zero_normal_is_never_met_for_free():
    goal = spec(at_least("meditation_minutes", 110, TargetKind.PERCENT_OF_BASELINE))
    zeros = {d: 0.0 for d in HISTORY_DAYS}
    result = score(goal, RankingMode.COMPLETION, {d: 0.0 for d in WEEK}, zeros)
    assert result.total == 0.0 and not any(r.met for r in result.days)
