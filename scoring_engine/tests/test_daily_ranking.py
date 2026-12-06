from datetime import date, timedelta

import pytest

from DB.pacts_DB.models import RankingMode
from scoring_engine.daily import IMPROVEMENT_CAP_SD, MISSING_DAY_IMPROVEMENT, score_member
from scoring_engine.ranking import lower_total_wins, rank_members
from scoring_engine.spec import Direction, ScoringSpec

START = date(2026, 12, 7)  # Monday
WEEK = [START + timedelta(days=i) for i in range(7)]
HISTORY_DAYS = [START - timedelta(days=i) for i in range(1, 15)]

SLEEP = ScoringSpec("sleep_duration_h", Direction.AT_LEAST, threshold=8, cap=9,
                    allowed_modes=tuple(RankingMode), rest_days=True)
GYM_4X = ScoringSpec("workouts", Direction.AT_LEAST, threshold=1, days_per_week=4)
STEPS = ScoringSpec("steps", Direction.AT_LEAST, allowed_modes=(RankingMode.IMPROVEMENT, RankingMode.RAW),
                    default_mode=RankingMode.IMPROVEMENT)


def score(spec, mode, values, history=None, recovery=None, user_id=1):
    return score_member(spec, mode, user_id, WEEK, values, history or {}, recovery or {})


def test_completion_partial_credit_for_daily_goal():
    result = score(SLEEP, RankingMode.COMPLETION, {d: 7.0 for d in WEEK})
    assert result.total == pytest.approx(7 / 8)
    assert all(r.progress == pytest.approx(7 / 8) for r in result.days)


def test_completion_capped_at_100_percent():
    assert score(SLEEP, RankingMode.COMPLETION, {d: 10.0 for d in WEEK}).total == 1.0


def test_days_per_week_goal_counts_qualifying_days():
    gym_days = {WEEK[0]: 1.0, WEEK[2]: 1.0, WEEK[4]: 1.0}  # 3 of 4
    values = {d: gym_days.get(d, 0.0) for d in WEEK}
    assert score(GYM_4X, RankingMode.COMPLETION, values).total == pytest.approx(0.75)


def test_gym_3x_vs_4x_compared_by_completion():
    gym_3x = ScoringSpec("workouts", Direction.AT_LEAST, threshold=1, days_per_week=3)
    three = {d: 1.0 if i in (0, 2, 4) else 0.0 for i, d in enumerate(WEEK)}
    a = score(gym_3x, RankingMode.COMPLETION, three, user_id=1)
    b = score(GYM_4X, RankingMode.COMPLETION, three, user_id=2)
    assert a.total == 1.0 and b.total == pytest.approx(0.75)


def test_missing_days_score_zero_in_completion():
    values = {d: 8.0 for d in WEEK[:3]}
    assert score(SLEEP, RankingMode.COMPLETION, values).total == pytest.approx(3 / 7)


def test_excused_rest_day_shrinks_target_not_rewarded():
    values = {d: 8.0 for d in WEEK}
    values[WEEK[2]] = 5.0  # poor night, low recovery -> excused
    result = score(SLEEP, RankingMode.COMPLETION, values, recovery={WEEK[2]: 20})
    assert result.total == 1.0  # 6 of 6 required days met
    assert [r.excused for r in result.days].count(True) == 1
    assert result.days[2].points == 0.0


def test_score_cap_on_raw():
    result = score(SLEEP, RankingMode.RAW, {d: 12.0 for d in WEEK})
    assert result.total == 9.0 and all(r.capped for r in result.days)


def test_improvement_vs_own_baseline_lets_beginner_win():
    beginner_hist = {d: 4000.0 + (i % 3) * 200 for i, d in enumerate(HISTORY_DAYS)}
    pro_hist = {d: 20000.0 + (i % 3) * 1000 for i, d in enumerate(HISTORY_DAYS)}
    beginner = score(STEPS, RankingMode.IMPROVEMENT, {d: 5000.0 for d in WEEK}, beginner_hist, user_id=1)
    pro = score(STEPS, RankingMode.IMPROVEMENT, {d: 20500.0 for d in WEEK}, pro_hist, user_id=2)
    assert beginner.total > pro.total
    assert rank_members([pro, beginner], lower_wins=False) == {1: 1, 2: 2}


def test_improvement_capped_at_two_sd():
    hist = {d: 5000.0 + (i % 2) * 100 for i, d in enumerate(HISTORY_DAYS)}
    result = score(STEPS, RankingMode.IMPROVEMENT, {d: 90000.0 for d in WEEK}, hist)
    assert result.total == IMPROVEMENT_CAP_SD


def test_improvement_missing_day_penalised_and_no_baseline_is_neutral():
    hist = {d: 5000.0 + (i % 2) * 100 for i, d in enumerate(HISTORY_DAYS)}
    result = score(STEPS, RankingMode.IMPROVEMENT, {}, hist)
    assert result.total == MISSING_DAY_IMPROVEMENT
    assert score(STEPS, RankingMode.IMPROVEMENT, {d: 9000.0 for d in WEEK}).total == 0.0


def test_lower_is_better_completion_and_raw():
    latency = ScoringSpec("sleep_latency_min", Direction.AT_MOST, threshold=15,
                          allowed_modes=(RankingMode.COMPLETION, RankingMode.RAW))
    assert score(latency, RankingMode.COMPLETION, {d: 30.0 for d in WEEK}).total == pytest.approx(0.5)
    fast = score(latency, RankingMode.RAW, {WEEK[0]: 10.0}, user_id=1)  # missing days excluded
    slow = score(latency, RankingMode.RAW, {d: 20.0 for d in WEEK}, user_id=2)
    assert fast.total == 10.0
    assert rank_members([slow, fast], lower_total_wins(latency, RankingMode.RAW)) == {1: 1, 2: 2}


def test_consistency_scores_distance_from_usual_bedtime():
    regular = ScoringSpec("sleep_onset_min", Direction.CONSISTENT, threshold=30)
    hist = {d: 660.0 for d in HISTORY_DAYS}  # usually asleep 23:00
    values = {d: 660.0 + (60 if i == 0 else 10) for i, d in enumerate(WEEK)}  # one night 1 h late
    result = score(regular, RankingMode.COMPLETION, values, hist)
    assert result.days[0].progress == pytest.approx(0.5)  # 60 min off, target 30
    assert result.days[1].progress == 1.0
    assert result.days[0].raw_value == 60.0  # stored as minutes off usual


def test_load_cap_marks_capped_days():
    training = ScoringSpec("workouts", Direction.AT_LEAST, threshold=1, load_cap=True,
                           allowed_modes=(RankingMode.RAW,), default_mode=RankingMode.RAW)
    hist = {START - timedelta(days=i): 1.0 for i in range(1, 29)}
    result = score(training, RankingMode.RAW, {d: 4.0 for d in WEEK}, hist)
    assert any(r.capped for r in result.days)
    assert result.total < 4.0


def test_ranking_ties_and_missing_totals():
    def member(uid, total):
        return type("R", (), {"user_id": uid, "total": total})()
    ranks = rank_members([member(1, 0.5), member(2, 0.9), member(3, 0.9), member(4, None)], lower_wins=False)
    assert ranks == {2: 1, 3: 1, 1: 3, 4: 4}
