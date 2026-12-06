from datetime import date, timedelta

from fair_play import detectors as d

DAY = date(2026, 12, 4)
HIST = {DAY - timedelta(days=i): 8000.0 + (i % 3) * 300 for i in range(1, 15)}


def test_impossible_values_only_on_checked_days_and_never_vitals():
    metrics = {"steps": {DAY: 70000.0, DAY - timedelta(days=20): 90000.0},
               "sleep_duration_min": {DAY: 1000.0}, "resting_hr_bpm": {DAY: 250.0}}
    hits = d.impossible_values(1, metrics, [DAY])
    assert {(h.metric, h.kind) for h in hits} == {("steps", "impossible_value"),
                                                  ("sleep_duration_min", "impossible_value")}


def test_spike_needs_ratio_z_and_history():
    assert [h.metric for h in d.spikes(1, {"steps": {**HIST, DAY: 40000.0}}, [DAY])] == ["steps"]
    assert d.spikes(1, {"steps": {**HIST, DAY: 15000.0}}, [DAY]) == []  # a good day, not 3x
    best = {**HIST, DAY - timedelta(days=2): 25000.0}
    assert d.spikes(1, {"steps": {**best, DAY: 40000.0}}, [DAY]) == []  # under 2x their best day
    short = {k: v for k, v in list(HIST.items())[:10]}
    assert d.spikes(1, {"steps": {**short, DAY: 40000.0}}, [DAY]) == []  # too little history
    assert d.spikes(1, {"resting_hr_bpm": {**HIST, DAY: 40000.0}}, [DAY]) == []  # vitals never


def test_spike_ignores_zero_normal():
    zeros = {DAY - timedelta(days=i): 0.0 for i in range(1, 15)}
    assert d.spikes(1, {"workout_minutes": {**zeros, DAY: 60.0}}, [DAY]) == []  # first workout is fine


def test_shared_device_needs_several_identical_days():
    days = [DAY - timedelta(days=i) for i in range(5)]
    same = {day: 9000.0 + i for i, day in enumerate(days)}
    other = {**same, days[3]: 1.0, days[4]: 2.0}  # matches on 3 days
    hits = d.shared_devices({1: same, 2: other, 3: {day: 5000.0 for day in days}}, days)
    assert {h.user_id for h in hits} == {1, 2} and len(hits) == 6
    two_days = {**same, days[2]: 3.0, days[3]: 1.0, days[4]: 2.0}
    assert d.shared_devices({1: same, 2: two_days}, days) == []
