"""Database access for Reyan's modules (login_consent, pact_services, messaging).

Holds the one engine these modules use, so tests can swap in an in-memory database
with `use_engine(DB.engine.get_engine(":memory:"))`. The engine and tables come from
Jay's `DB/engine.py`; this file only remembers which engine to use.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.engine import Engine
from sqlmodel import Session

import configs
from DB.engine import get_engine as _make_engine
from DB.engine import init_db
from login_consent import models as _login_models  # noqa: F401  (registers Credential)

_engine: Engine | None = None


def use_engine(engine: Engine) -> None:
    """Point every Reyan module at this engine and create any missing tables."""
    global _engine
    _engine = engine
    init_db(engine)


def engine() -> Engine:
    if _engine is None:
        use_engine(_make_engine())
    return _engine


@contextmanager
def session_scope() -> Iterator[Session]:
    """Session that commits on success and rolls back on any error."""
    with Session(engine()) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, committed at the end."""
    with session_scope() as session:
        yield session


def local_today() -> date:
    """Today in the app's timezone (configs.TIMEZONE), used for pact day boundaries."""
    return datetime.now(ZoneInfo(configs.TIMEZONE)).date()
