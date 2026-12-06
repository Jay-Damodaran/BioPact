"""Pulls recent SensorBio data for every org user into DailyMetric.

Incremental: each run fetches only days after the user's last synced day, plus the
last `refetch_days` again (SensorBio may still be processing them). Users with no
data in their most recent days are skipped early to save API calls.
"""
import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.engine import Engine

import configs
from data_sync import extract
from data_sync.client import SensorBioClient, SensorBioError
from data_sync.store import ensure_user, last_synced_day, upsert_metrics
from DB.engine import session_scope

log = logging.getLogger(__name__)

NO_DATA_PROBE_DAYS = 3  # skip a new user if their newest 3 days are all empty
DEFAULT_REFETCH_DAYS = 2


@dataclass(frozen=True)
class SyncReport:
    users_seen: int = 0
    users_synced: int = 0
    users_skipped: int = 0  # no recent data
    days_with_data: int = 0
    rows_written: int = 0
    errors: int = 0

    def __add__(self, other: "SyncReport") -> "SyncReport":
        return SyncReport(*(a + b for a, b in zip(self.__dict__.values(), other.__dict__.values())))


def days_to_fetch(last_synced: Optional[date], today: date, days_back: int,
                  refetch_days: int = DEFAULT_REFETCH_DAYS) -> list[date]:
    """Days to request, newest first."""
    start = today - timedelta(days=days_back - 1)
    if last_synced is not None:
        start = max(start, last_synced - timedelta(days=refetch_days - 1))
    return [today - timedelta(days=i) for i in range((today - start).days + 1)]


def _fetch(fetch, parse, sb_id: str, day: date) -> tuple[extract.Metrics, int]:
    try:
        return parse(fetch(sb_id, day)), 0
    except SensorBioError as exc:
        log.warning("%s (day %s)", exc, day)
        return {}, 1


def _fetch_day(client: SensorBioClient, sb_id: str, day: date) -> tuple[extract.Metrics, int]:
    """All metrics for one user and day, plus the number of failed requests.

    A day counts as worn only if it has scores, sleep or steps. Calories alone do not
    count: SensorBio estimates resting calories even when the band was never worn.
    """
    wear_calls = ((client.scores, extract.extract_scores), (client.sleep, extract.extract_sleep),
                  (client.steps, extract.extract_steps))
    metrics: extract.Metrics = {}
    errors = 0
    for fetch, parse in wear_calls:
        found, failed = _fetch(fetch, parse, sb_id, day)
        metrics, errors = {**metrics, **found}, errors + failed
    if not metrics:
        return {}, errors
    found, failed = _fetch(client.calories, extract.extract_calories, sb_id, day)
    return {**metrics, **found}, errors + failed


def _local_midnight_ms(day: date, tz: ZoneInfo) -> int:
    return int(datetime.combine(day, time.min, tz).timestamp() * 1000)


def _add_workouts(client: SensorBioClient, sb_id: str, by_day: dict[date, extract.Metrics],
                  tz_name: str) -> tuple[dict[date, extract.Metrics], int]:
    """Adds activity metrics (workouts, meditation, per type) to every worn day."""
    tz = ZoneInfo(tz_name)
    since = _local_midnight_ms(min(by_day), tz)
    until = _local_midnight_ms(max(by_day) + timedelta(days=1), tz)
    try:
        activity = extract.summarise_activities(client.activities(sb_id, since, until), tz_name)
    except SensorBioError as exc:
        log.warning("%s (activities)", exc)
        return by_day, 1
    return {day: {**m, **activity.get(day, extract.empty_activity_day())}
            for day, m in by_day.items()}, 0


def sync_user(engine: Engine, client: SensorBioClient, sb_id: str, name: str, today: date,
              days_back: int, refetch_days: int, tz_name: str) -> SyncReport:
    with session_scope(engine) as session:
        user_id = ensure_user(session, sb_id, name)
        last = last_synced_day(session, user_id)

    by_day: dict[date, extract.Metrics] = {}
    errors = 0
    for i, day in enumerate(days_to_fetch(last, today, days_back, refetch_days)):
        metrics, day_errors = _fetch_day(client, sb_id, day)
        errors += day_errors
        if metrics:
            by_day[day] = metrics
        if last is None and not by_day and i + 1 >= NO_DATA_PROBE_DAYS:
            return SyncReport(users_seen=1, users_skipped=1, errors=errors)
    if not by_day:
        return SyncReport(users_seen=1, users_skipped=1, errors=errors)

    by_day, workout_errors = _add_workouts(client, sb_id, by_day, tz_name)
    with session_scope(engine) as session:
        rows = sum(upsert_metrics(session, user_id, day, m) for day, m in by_day.items())
    return SyncReport(users_seen=1, users_synced=1, days_with_data=len(by_day),
                      rows_written=rows, errors=errors + workout_errors)


def sync_all(engine: Engine, client: SensorBioClient, today: Optional[date] = None,
             days_back: int = configs.SYNC_DAYS_BACK,
             refetch_days: int = DEFAULT_REFETCH_DAYS,
             tz_name: str = configs.TIMEZONE) -> SyncReport:
    """Sync every SensorBio org user. Returns counts only (no health data)."""
    today = today or datetime.now(ZoneInfo(tz_name)).date()
    sb_ids = client.user_ids()
    try:
        names = client.user_names()
    except SensorBioError as exc:
        log.warning("%s: using default display names", exc)
        names = {}

    report = SyncReport()
    for sb_id in sb_ids:
        report = report + sync_user(engine, client, sb_id, names.get(sb_id, ""), today,
                                    days_back, refetch_days, tz_name)
    log.info("Sync done: %s", report)
    return report
