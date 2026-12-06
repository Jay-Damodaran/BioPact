from datetime import date

import pytest

from data_sync import extract
from data_sync.tests import fakes
from DB.bioprofiles_DB.metrics import CATALOGUE


def test_scores_extracted():
    assert extract.extract_scores(fakes.scores()) == {
        "sleep_score": 80, "activity_score": 60, "recovery_score": 70}


@pytest.mark.parametrize("payload", [None, {}, fakes.scores(processing=True),
                                     fakes.scores(sleep=0, activity=0, recovery=0)])
def test_scores_missing_processing_or_zero_skipped(payload):
    assert extract.extract_scores(payload) == {}


def test_sleep_metrics():
    # 23:30 -> 07:30 local (CST = UTC-6)
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 5, 30), fakes.ms(2026, 12, 3, 13, 30))
    out = extract.extract_sleep(fakes.sleep(session))
    assert out["sleep_duration_h"] == pytest.approx(410 / 60, abs=1e-3)
    assert out["time_in_bed_h"] == 8
    assert out["sleep_onset_min"] == 690  # 23:30 = 11.5 h after noon
    assert out["wake_time_min"] == 450  # 07:30
    assert (out["resting_hr"], out["resting_hrv"]) == (55, 62)
    assert (out["deep_sleep_min"], out["awakenings"]) == (90, 3)


def test_sleep_onset_after_midnight_stays_continuous():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 7), fakes.ms(2026, 12, 3, 14))  # 01:00 local
    assert extract.extract_sleep(fakes.sleep(session))["sleep_onset_min"] == 780


def test_sleep_uses_longest_session():
    nap = fakes.sleep_session(fakes.ms(2026, 12, 3, 20), fakes.ms(2026, 12, 3, 21), light=50, deep=0, rem=0)
    night = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    out = extract.extract_sleep(fakes.sleep(nap, night))
    assert out["time_in_bed_h"] == 8


@pytest.mark.parametrize("payload", [None, {"data": []},
                                     fakes.sleep(fakes.sleep_session(0, 1, light=0, deep=0, rem=0))])
def test_sleep_empty(payload):
    assert extract.extract_sleep(payload) == {}


def test_sleep_tolerates_bad_fields():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    broken = {**session, "biometrics": None, "arousal_count": "n/a", "tz_offset": None}
    out = extract.extract_sleep(fakes.sleep(broken))
    assert "sleep_duration_h" in out and "resting_hr" not in out and "awakenings" not in out


def test_steps_and_calories():
    assert extract.extract_steps(fakes.steps()) == {
        "steps": 8000, "step_distance_mi": 3.5, "step_active_min": 60}
    assert extract.extract_calories(fakes.calories()) == {
        "total_calories": 2200, "active_calories": 500, "workout_calories": 200}


def test_zero_step_or_calorie_day_means_not_worn():
    assert extract.extract_steps(fakes.steps(count=0)) == {}
    assert extract.extract_calories(fakes.calories(total=0)) == {}
    assert extract.extract_steps(None) == {}


def test_workouts_counted_per_local_day_excluding_spot_checks():
    activities = [
        {"name": "Gym Workout", "timestamp": fakes.ms(2026, 12, 3, 23)},  # Dec 3 17:00 CST
        {"name": "Gym Workout", "timestamp": fakes.ms(2026, 12, 4, 3)},  # Dec 3 21:00 CST
        {"name": "Spot Check", "timestamp": fakes.ms(2026, 12, 3, 23)},
        {"name": "Run", "timestamp": fakes.ms(2026, 12, 4, 15)},  # Dec 4
        {"name": "Gym Workout"},  # no timestamp
    ]
    counts = extract.count_workouts(activities, "America/Chicago")
    assert counts == {date(2026, 12, 3): 2, date(2026, 12, 4): 1}


def test_every_extracted_metric_is_in_the_catalogue():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    names = {*extract.extract_scores(fakes.scores()), *extract.extract_sleep(fakes.sleep(session)),
             *extract.extract_steps(fakes.steps()), *extract.extract_calories(fakes.calories()),
             "workouts"}
    assert names <= set(CATALOGUE)
