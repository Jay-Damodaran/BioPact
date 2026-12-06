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
    assert out["sleep_duration_min"] == 410
    assert out["time_in_bed_min"] == 480
    assert out["sleep_onset_min"] == 690  # 23:30 = 11.5 h after noon
    assert out["wake_time_min"] == 450  # 07:30
    assert out["sleep_midpoint_min"] == 930  # 03:30
    assert out["sleep_efficiency_pct"] == pytest.approx(100 * 410 / 480, abs=1e-3)
    assert out["awake_time_min"] == 20
    assert (out["resting_hr_bpm"], out["resting_hrv_ms"]) == (55, 62)
    assert (out["sleep_avg_hr_bpm"], out["sleep_hrv_ms"]) == (58, 48)
    assert (out["sleep_spo2_pct"], out["sleep_resp_rate_brpm"]) == (96, 14)
    assert (out["light_sleep_min"], out["deep_sleep_min"], out["awakenings"]) == (240, 90, 3)


def test_sleep_onset_after_midnight_stays_continuous():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 7), fakes.ms(2026, 12, 3, 14))  # 01:00 local
    assert extract.extract_sleep(fakes.sleep(session))["sleep_onset_min"] == 780


def test_sleep_uses_longest_session():
    nap = fakes.sleep_session(fakes.ms(2026, 12, 3, 20), fakes.ms(2026, 12, 3, 21), light=50, deep=0, rem=0)
    night = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    out = extract.extract_sleep(fakes.sleep(nap, night))
    assert out["time_in_bed_min"] == 480


@pytest.mark.parametrize("payload", [None, {"data": []},
                                     fakes.sleep(fakes.sleep_session(0, 1, light=0, deep=0, rem=0))])
def test_sleep_empty(payload):
    assert extract.extract_sleep(payload) == {}


def test_sleep_tolerates_bad_fields():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    broken = {**session, "biometrics": None, "arousal_count": "n/a", "tz_offset": None}
    out = extract.extract_sleep(fakes.sleep(broken))
    assert "sleep_duration_min" in out and "resting_hr_bpm" not in out and "awakenings" not in out


def test_steps_and_calories():
    assert extract.extract_steps(fakes.steps()) == {
        "steps": 8000, "step_distance_mi": 3.5, "step_active_min": 60}
    assert extract.extract_calories(fakes.calories()) == {
        "total_calories": 2200, "active_calories": 500, "workout_calories": 200,
        "resting_calories": 1500, "step_calories": 300}


def test_step_distance_converted_to_miles():
    assert extract.extract_steps(fakes.steps(distance=10, distance_unit="km"))["step_distance_mi"] == pytest.approx(6.21371, abs=1e-3)
    assert extract.extract_steps(fakes.steps(distance=2, distance_unit="mile"))["step_distance_mi"] == 2
    assert "step_distance_mi" not in extract.extract_steps(fakes.steps(distance_unit=""))  # unknown unit


def test_zero_step_or_calorie_day_means_not_worn():
    assert extract.extract_steps(fakes.steps(count=0)) == {}
    assert extract.extract_calories(fakes.calories(total=0)) == {}
    assert extract.extract_steps(None) == {}


def test_activities_summarised_per_local_day_and_type():
    def detail(active_s, duration_s):
        return [{"active_time": active_s, "duration": duration_s}]

    activities = [
        {"name": "Gym Workout", "timestamp": fakes.ms(2026, 12, 3, 23), "activities": detail(3000, 3300)},  # Dec 3
        {"name": "Running", "timestamp": fakes.ms(2026, 12, 4, 3), "activities": detail(0, 1200)},  # Dec 3 21:00 CST
        {"name": "Spot Check", "timestamp": fakes.ms(2026, 12, 3, 23)},
        {"name": "Meditation", "timestamp": fakes.ms(2026, 12, 3, 23), "activities": detail(600, 600)},
        {"name": "Yoga", "timestamp": fakes.ms(2026, 12, 4, 15), "activities": None},  # Dec 4, no details
        {"name": "Gym Workout"},  # no timestamp
    ]
    out = extract.summarise_activities(activities, "America/Chicago")
    dec3, dec4 = out[date(2026, 12, 3)], out[date(2026, 12, 4)]
    assert (dec3["workouts"], dec3["workout_minutes"]) == (2, 70)  # 50 active + 20 (duration fallback)
    assert (dec3["gym_sessions"], dec3["gym_minutes"]) == (1, 50)
    assert (dec3["running_sessions"], dec3["running_minutes"]) == (1, 20)
    assert (dec3["meditation_sessions"], dec3["meditation_minutes"]) == (1, 10)  # kept, not a workout
    assert dec3["spot_checks"] == 1
    assert (dec4["workouts"], dec4["yoga_sessions"], dec4["yoga_minutes"]) == (1, 1, 0)  # no details


def test_unknown_activity_counts_towards_totals_only():
    out = extract.summarise_activities(
        [{"name": "Rowing", "timestamp": fakes.ms(2026, 12, 3, 18), "activities": [{"active_time": 600}]}],
        "America/Chicago")[date(2026, 12, 3)]
    assert (out["workouts"], out["workout_minutes"]) == (1, 10)
    assert set(out) == set(extract.empty_activity_day())


def test_every_extracted_metric_is_in_the_catalogue():
    session = fakes.sleep_session(fakes.ms(2026, 12, 3, 5), fakes.ms(2026, 12, 3, 13))
    names = {*extract.extract_scores(fakes.scores()), *extract.extract_sleep(fakes.sleep(session)),
             *extract.extract_steps(fakes.steps()), *extract.extract_calories(fakes.calories()),
             *extract.empty_activity_day()}
    assert names <= set(CATALOGUE)


def test_catalogue_has_every_activity_type():
    for kind in extract.EXERCISE_TYPES.values():
        assert {f"{kind}_sessions", f"{kind}_minutes"} <= set(CATALOGUE)
