from goal_helpers import make_rule

from goal_compiler.rules import MAX_DAY_SCORE, evaluate_day, evaluate_period, preview
from goal_compiler.schema import Condition


def test_absolute_at_least():
    rule = make_rule(kind="absolute", target=8000)
    assert evaluate_day(rule, {"steps": 9000}, {}).met is True
    missed = evaluate_day(rule, {"steps": 4000}, {})
    assert missed.met is False and missed.score == 0.5


def test_score_is_capped():
    rule = make_rule(kind="absolute", target=1000)
    assert evaluate_day(rule, {"steps": 50000}, {}).score == MAX_DAY_SCORE


def test_percent_of_baseline():
    rule = make_rule(target=110)
    assert evaluate_day(rule, {"steps": 8800}, {"steps": 8000}).met is True
    assert evaluate_day(rule, {"steps": 8700}, {"steps": 8000}).met is False


def test_zero_baseline_uses_floor():
    # someone who never works out: 110% of 0 must not make every day a success
    rule = make_rule(metric="workout_minutes", target=110)
    assert evaluate_day(rule, {"workout_minutes": 0}, {"workout_minutes": 0}).met is False
    assert evaluate_day(rule, {"workout_minutes": 11}, {"workout_minutes": 0}).met is True


def test_within_distance_of_baseline():
    rule = make_rule(metric="sleep_midpoint_min", comparator="within", kind="distance_from_baseline",
                     target=30, category="sleep", rest=False)
    assert evaluate_day(rule, {"sleep_midpoint_min": 920}, {"sleep_midpoint_min": 900}).met is True
    late = evaluate_day(rule, {"sleep_midpoint_min": 960}, {"sleep_midpoint_min": 900})
    assert late.met is False and late.score == 0.5


def test_at_most():
    rule = make_rule(metric="sleep_onset_min", comparator="at_most", kind="absolute", target=660,
                     category="sleep", rest=False)
    assert evaluate_day(rule, {"sleep_onset_min": 640}, {}).met is True
    assert evaluate_day(rule, {"sleep_onset_min": 700}, {}).met is False


def test_all_conditions_must_hold():
    rule = make_rule(metric="sleep_duration_min", kind="absolute", target=420, category="sleep", rest=False)
    rule.conditions.append(Condition(metric="sleep_duration_min", comparator="at_most",
                                     target_kind="absolute", target=540))
    assert evaluate_day(rule, {"sleep_duration_min": 480}, {}).met is True
    assert evaluate_day(rule, {"sleep_duration_min": 600}, {}).met is False


def test_missing_data_is_skipped_not_failed():
    rule = make_rule()
    day = evaluate_day(rule, {"date": "2026-12-01"}, {"steps": 8000})
    assert day.met is None and day.score is None
    no_baseline = evaluate_day(rule, {"steps": 9000}, {})
    assert no_baseline.met is None


def test_rest_day_credit_needs_data():
    rule = make_rule(target=110)
    rest = evaluate_day(rule, {"steps": 2000}, {"steps": 8000}, recovery_low=True)
    assert rest.met is True and rest.rest_day is True
    # taking the band off is not a rest day
    assert evaluate_day(rule, {}, {"steps": 8000}, recovery_low=True).met is None
    # no rest credit on rules without it
    sleep_rule = make_rule(rest=False)
    assert evaluate_day(sleep_rule, {"steps": 2000}, {"steps": 8000}, recovery_low=True).met is False


def test_period_summary():
    rule = make_rule(kind="absolute", target=8000, days_required=4)
    values = [9000, 3000, 9000, 9000, None, 2000, 9000]
    days = [evaluate_day(rule, {"date": f"d{i}", "steps": v}, {}) for i, v in enumerate(values)]
    period = evaluate_period(rule, days)
    assert period.days_with_data == 6
    assert period.days_met == 4
    assert period.completed is True
    assert period.completion_pct == 1.0
    assert period.longest_streak == 2
    assert period.comeback_days == 2


def test_completion_pct_capped_and_partial():
    rule = make_rule(kind="absolute", target=8000, days_required=5)
    days = [evaluate_day(rule, {"steps": 9000}, {}) for _ in range(2)]
    period = evaluate_period(rule, days)
    assert period.completed is False and period.completion_pct == 0.4


def test_preview_shape():
    rule = make_rule(kind="absolute", target=8000)
    out = preview(rule, [{"date": "2026-12-01", "steps": 9000}, {"date": "2026-12-02", "steps": 100}],
                  {}, low_recovery_dates={"2026-12-02"})
    assert out["summary"]["days_met"] == 2
    assert out["days"][1]["rest_day"] is True


def test_ranking_improvement_vs_raw():
    from goal_compiler.rules import places, ranking_score

    rule = make_rule(target=110)  # steps, 110% of each person's normal
    beginner = [evaluate_day(rule, {"steps": s}, {"steps": 3000}) for s in (3400, 3500, 3600)]
    athlete = [evaluate_day(rule, {"steps": s}, {"steps": 15000}) for s in (15500, 15000, 16000)]
    improvement = {"beginner": ranking_score(rule, beginner, "improvement"),
                   "athlete": ranking_score(rule, athlete, "improvement")}
    raw = {"beginner": ranking_score(rule, beginner, "raw"), "athlete": ranking_score(rule, athlete, "raw")}
    assert places(improvement) == {"beginner": 1, "athlete": 2}  # the beginner beat their normal every day
    assert places(raw) == {"athlete": 1, "beginner": 2}  # the athlete walked more


def test_raw_direction_and_consistency():
    from goal_compiler.rules import ranking_score

    bedtime = make_rule(metric="sleep_onset_min", comparator="at_most", kind="absolute", target=720,
                        category="sleep", rest=False)
    early = [evaluate_day(bedtime, {"sleep_onset_min": 600}, {})]
    late = [evaluate_day(bedtime, {"sleep_onset_min": 700}, {})]
    assert ranking_score(bedtime, early, "raw") > ranking_score(bedtime, late, "raw")  # earlier wins
    steady = make_rule(metric="sleep_midpoint_min", comparator="within", kind="distance_from_baseline",
                       target=45, category="sleep", rest=False)
    close = [evaluate_day(steady, {"sleep_midpoint_min": 905}, {"sleep_midpoint_min": 900})]
    far = [evaluate_day(steady, {"sleep_midpoint_min": 990}, {"sleep_midpoint_min": 900})]
    assert ranking_score(steady, close, "raw") > ranking_score(steady, far, "raw")  # most consistent wins


def test_places_ties_and_no_data():
    from goal_compiler.rules import places, ranking_score

    assert places({"a": 0.9, "b": 0.9, "c": 0.5, "d": None}) == {"a": 1, "b": 1, "c": 3, "d": None}
    assert ranking_score(make_rule(), [evaluate_day(make_rule(), {}, {})], "raw") is None
