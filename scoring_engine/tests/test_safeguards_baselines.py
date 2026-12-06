from datetime import date, timedelta

import pytest

from scoring_engine.baselines import compute_baseline
from scoring_engine.safeguards import excused_days, load_capped_value

DAY = date(2026, 12, 7)  # a Monday


def days_before(day, n):
    return [day - timedelta(days=i) for i in range(1, n + 1)]


def test_baseline_median_and_robust_spread():
    b = compute_baseline([8000, 8200, 7800, 8100, 7900, 30000])  # one marathon day
    assert b.center == pytest.approx(8050)
    assert b.spread < 500  # the outlier barely moves it
    assert b.n_days == 6


def test_baseline_needs_three_days():
    assert compute_baseline([1, 2]) is None


def test_baseline_spread_never_zero():
    assert compute_baseline([0, 0, 0, 0]).spread > 0
    assert compute_baseline([7, 7, 7]).spread == pytest.approx(0.35)  # 5% of center


def test_load_cap_limits_a_spike():
    # 22 days of 1 workout, then 6 days of 2 (the spike is part of the 28-day window):
    # usual week = 34 / 4 = 8.5, limit = 12.75, already done in the last 6 days = 12
    history = {d: 1.0 for d in days_before(DAY, 28)}
    history.update({d: 2.0 for d in days_before(DAY, 6)})
    assert load_capped_value(DAY, 2.0, history) == pytest.approx(0.75)
    history.update({d: 3.0 for d in days_before(DAY, 6)})  # a bigger spike: nothing left
    assert load_capped_value(DAY, 2.0, history) == 0.0


def test_load_cap_allows_normal_training():
    history = {d: 1.0 for d in days_before(DAY, 28)}
    assert load_capped_value(DAY, 1.0, history) == 1.0
    assert load_capped_value(DAY, 6.0, history) == pytest.approx(4.5)  # 10.5 - 6 already done


def test_load_cap_off_with_little_history_or_zero_usual_load():
    assert load_capped_value(DAY, 9.0, {d: 1.0 for d in days_before(DAY, 10)}) == 9.0
    assert load_capped_value(DAY, 9.0, {d: 0.0 for d in days_before(DAY, 28)}) == 9.0


def test_excused_days_low_recovery_and_goal_missed_only():
    week = [DAY + timedelta(days=i) for i in range(7)]
    met = {week[0]: True, week[1]: False, week[2]: False, week[3]: False, week[4]: False}
    recovery = {week[0]: 10, week[1]: 10, week[2]: 80, week[3]: 20, week[4]: 30}
    # day 0 met its goal (not excused), day 2 recovered fine; 1 and 3 excused; 4 over the weekly limit
    assert excused_days(week, met, recovery) == {week[1], week[3]}


def test_excused_limit_resets_each_week():
    days = [DAY + timedelta(days=i) for i in range(14)]
    excused = excused_days(days, {}, {d: 5 for d in days})
    assert len(excused) == 4


def test_no_recovery_data_means_no_excuse():
    assert excused_days([DAY], {DAY: False}, {}) == frozenset()


def test_load_cap_never_allows_less_than_the_goal():
    # 28 days: 7 workouts in days 7-28 plus 3 in the last six days = 10, so 2.5 a week
    week_so_far = {DAY - timedelta(days=i): (1.0 if i in (1, 3, 5) or (i >= 7 and i % 7 in (0, 3)) else 0.0)
                   for i in range(1, 29)}
    assert load_capped_value(DAY, 1.0, week_so_far) == pytest.approx(0.75)  # 1.5 x 2.5 - 3 done
    assert load_capped_value(DAY, 1.0, week_so_far, goal_week=4.0) == 1.0  # the goal's 4th workout counts
    assert load_capped_value(DAY, 2.0, week_so_far, goal_week=4.0) == 1.0  # but nothing beyond it
