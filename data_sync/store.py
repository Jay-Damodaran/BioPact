"""All database writes made by data_sync.

- DailyMetric: data_sync is its only writer.
- User: for the demo, data_sync creates a user per SensorBio org member (team
  decision, see DECISIONS.md). Only id, display name and SensorBio ID are stored;
  email, birthday, height and weight from SensorBio are never saved.
"""
from datetime import date
from typing import Optional

from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, select

from DB.bioprofiles_DB.models import DailyMetric
from DB.common import utc_now
from DB.users_DB.models import User


def ensure_user(session: Session, sensorbio_user_id: str, display_name: str) -> int:
    """Our user ID for a SensorBio user, creating the user if needed."""
    user = session.exec(select(User).where(User.sensorbio_user_id == sensorbio_user_id)).first()
    if user is None:
        user = User(display_name=display_name or "BioPact member",
                    sensorbio_user_id=sensorbio_user_id)
        session.add(user)
        session.flush()
    return user.id


def last_synced_day(session: Session, user_id: int, source: str = "sensorbio") -> Optional[date]:
    query = select(func.max(DailyMetric.day)).where(
        DailyMetric.user_id == user_id, DailyMetric.source == source)
    return session.exec(query).one()


def upsert_metrics(session: Session, user_id: int, day: date, metrics: dict[str, float],
                   source: str = "sensorbio") -> int:
    """Insert or update one row per metric. Returns the number of rows written."""
    if not metrics:
        return 0
    now = utc_now()
    rows = [{"user_id": user_id, "day": day, "metric": name, "value": value,
             "source": source, "synced_at": now} for name, value in metrics.items()]
    stmt = insert(DailyMetric).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "day", "metric"],
        set_={"value": stmt.excluded.value, "source": stmt.excluded.source,
              "synced_at": stmt.excluded.synced_at},
    )
    session.exec(stmt)
    return len(rows)


def delete_simulated(session: Session) -> int:
    """Delete every simulated (demo seed) row. Real SensorBio rows are untouched."""
    rows = session.exec(select(DailyMetric).where(DailyMetric.source == "simulated")).all()
    for row in rows:
        session.delete(row)
    session.flush()
    return len(rows)
