"""Made-up payloads in the real SensorBio response shapes (values are invented)."""
from datetime import date, datetime, timezone

CST = -360  # tz_offset in minutes, as SensorBio sends it


def ms(year, month, day, hour, minute=0) -> int:
    """UTC time as epoch milliseconds."""
    return int(datetime(year, month, day, hour, minute, tzinfo=timezone.utc).timestamp() * 1000)


def scores(sleep=80, activity=60, recovery=70, processing=False) -> dict:
    return {"sleep": {"value": sleep, "processing": processing, "duration_secs": 27000},
            "activity": {"value": activity, "processing": processing},
            "recovery": {"value": recovery, "processing": processing, "stage": "ready"}}


def sleep_session(start_ms, end_ms, light=240, deep=90, rem=80, onset_ms=None, wake_ms=None) -> dict:
    return {"start_timestamp": start_ms, "end_timestamp": end_ms, "tz_offset": CST,
            "light_sleep_mins": light, "deep_sleep_mins": deep, "rem_sleep_mins": rem,
            "fall_asleep_mins": 12, "arousal_count": 3,
            "sleep_onset": onset_ms or start_ms, "wakeup_time": wake_ms or end_ms,
            "avg_heart_rate": 58, "awake_time_mins": 20,
            "biometrics": {"resting_bpm": 55, "resting_hrv": 62, "hrv": 48, "spo2": 96, "brpm": 14}}


def sleep(*sessions) -> dict:
    return {"data": list(sessions)}


def steps(count=8000, distance=3.5, duration_s=3600, distance_unit="miles") -> dict:
    return {"date": "2026-12-03", "granularity": "day", "metrics": [
        {"type": "Steps", "value": count}, {"type": "Distance", "value": distance, "unit": distance_unit},
        {"type": "Duration", "value": duration_s}, {"type": "Calories", "value": 300}]}


def calories(total=2200, active=500, workout=200) -> dict:
    return {"metrics": [{"type": "Total Calories", "value": total},
                        {"type": "Active Calories", "value": active},
                        {"type": "Workout Calories", "value": workout},
                        {"type": "Resting Calories", "value": 1500},
                        {"type": "Step Calories", "value": 300}]}


class FakeClient:
    """Duck-typed SensorBioClient. `days_with_data` maps user ID -> set of dates."""

    def __init__(self, days_with_data: dict[str, set[date]], workouts_ms=None, fail=None):
        self.days = days_with_data
        self.workouts_ms = workouts_ms or {}
        self.fail = fail or set()  # endpoint names that raise
        self.calls: list[tuple[str, str, date]] = []

    def _maybe(self, endpoint, user_id, day, payload):
        from data_sync.client import SensorBioError
        self.calls.append((endpoint, user_id, day))
        if endpoint in self.fail:
            raise SensorBioError(f"/v1/{endpoint}", 500)
        return payload if day in self.days.get(user_id, set()) else None

    def user_ids(self):
        return list(self.days)

    def user_names(self):
        return {uid: f"User {uid}" for uid in self.days}

    def scores(self, uid, day):
        return self._maybe("scores", uid, day, scores())

    def sleep(self, uid, day):
        return self._maybe("sleep", uid, day, sleep(sleep_session(ms(2026, 12, 3, 5), ms(2026, 12, 3, 13))))

    def steps(self, uid, day):
        return self._maybe("steps", uid, day, steps())

    def calories(self, uid, day):
        # Like the real API: resting calories are estimated even on days never worn.
        self._maybe("calories", uid, day, None)
        return calories()

    def activities(self, uid, since_ms, until_ms):
        if "activities" in self.fail:
            from data_sync.client import SensorBioError
            raise SensorBioError("/v1/activities", 500)
        return [{"name": "Gym Workout", "timestamp": t,
                 "activities": [{"active_time": 1800, "duration": 2000}]}
                for t in self.workouts_ms.get(uid, []) if since_ms <= t < until_ms]
