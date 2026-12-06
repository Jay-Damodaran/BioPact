"""The one SQLite database: engine, sessions and table creation.

Usage:
    from DB.engine import get_engine, init_db, session_scope
    engine = get_engine()
    init_db(engine)
    with session_scope(engine) as session:
        ...
"""
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import configs

# One file for every logical store (team decision); set DB_PATH in .env to move it.
# once the team agrees to the shared-file change.
DB_PATH: Path = configs.DB_PATH
IN_MEMORY = ":memory:"


def _register_models() -> None:
    """Import every table module so SQLModel.metadata knows all tables."""
    from DB.bioprofiles_DB import models as _bio  # noqa: F401
    from DB.coupons_DB import models as _coupons  # noqa: F401
    from DB.fair_play_DB import models as _fair  # noqa: F401
    from DB.goal_DB import models as _goal  # noqa: F401
    from DB.pacts_DB import models as _pacts  # noqa: F401
    from DB.scores_DB import models as _scores  # noqa: F401
    from DB.users_DB import models as _users  # noqa: F401


BUSY_TIMEOUT_MS = 15000  # wait this long for another writer instead of "database is locked"


def _enable_sqlite_pragmas(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    cursor.close()


def _enable_wal(dbapi_connection, _record) -> None:
    """File databases only: readers don't wait for writers (the background refresh writes
    for minutes while the app serves requests). The setting is stored in the file."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def get_engine(path: Optional[str | Path] = None) -> Engine:
    """Engine for the database file, or an in-memory database for tests (path=':memory:')."""
    if str(path) == IN_MEMORY:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,  # one shared connection, so the in-memory DB persists
            hide_parameters=True,
        )
    else:
        db_file = Path(path) if path else DB_PATH
        db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            f"sqlite:///{db_file}",
            connect_args={"check_same_thread": False},
            hide_parameters=True,  # keep health values out of error messages and logs
        )
        event.listen(engine, "connect", _enable_wal)
    event.listen(engine, "connect", _enable_sqlite_pragmas)
    return engine


def init_db(engine: Engine) -> None:
    """Create any missing tables. Safe to call repeatedly."""
    _register_models()
    SQLModel.metadata.create_all(engine)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Session that commits on success and rolls back on any error."""
    with Session(engine) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
