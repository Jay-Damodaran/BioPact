"""Keeps data and leaderboards fresh while the app runs: sync, fair-play checks, scores, tiers.

This is the "Sync now / timer" trigger from ARCHITECTURE.md ("data_sync and
scoring_engine run on their own"). Nothing calls back into it, and scoring_engine never
calls data_sync, so arrows still point one way.

    refresh(engine)                 one pass, returns counts (also used by POST /api/sync)
    start_background_refresh()      a daemon thread that refreshes every REFRESH_EVERY_S

In main.py's lifespan, one line:  data_sync.refresh.start_background_refresh()

Without SENSORBIO_ORG_API_KEY (e.g. a teammate using a copied database), the sync step
is skipped and pacts are still scored. Logs carry counts and exception types only.
"""
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.engine import Engine

from data_sync.client import SensorBioClient
from data_sync.sync import SyncReport, sync_all
from DB.engine import get_engine, init_db
from fair_play.service import detect
from scoring_engine.run import score_all, yesterday
from scoring_engine.league import apply_league_moves
from scoring_engine.tiers import compute_tiers

log = logging.getLogger(__name__)

REFRESH_EVERY_S = 15 * 60  # a sync pass takes a few minutes (API pacing), so not more often
FIRST_REFRESH_DELAY_S = 5  # let the server finish starting first

ClientFactory = Callable[[], Any]  # returns a SensorBioClient (or a test fake)

_lock = threading.Lock()  # one refresh at a time (timer and "Sync now" share it)


@dataclass(frozen=True)
class RefreshReport:
    as_of: date
    sync: Optional[SyncReport]  # None when skipped or failed
    sync_note: str  # "ok", "skipped: no API key", "failed: <ExceptionType>"
    flags: dict[str, int]  # fair_play: {"checked_users": n, "new_flags": n}
    pacts: dict[str, int]  # {"scored": n, "skipped": n}
    tiers: int  # users given a tier


def _sync(engine: Engine, client_factory: ClientFactory, today: Optional[date]) -> tuple[Optional[SyncReport], str]:
    try:
        client = client_factory()
    except RuntimeError:  # configs.require: key not set
        return None, "skipped: no API key"
    try:
        return sync_all(engine, client, today=today), "ok"
    except Exception as exc:  # scoring still runs on the data we already have
        log.error("Refresh sync failed: %s", type(exc).__name__)
        return None, f"failed: {type(exc).__name__}"
    finally:
        close = getattr(client, "close", None)
        if close:
            close()


def refresh(engine: Optional[Engine] = None, client_factory: ClientFactory = SensorBioClient.from_configs,
            today: Optional[date] = None) -> Optional[RefreshReport]:
    """Sync new data, score pacts up to yesterday, promote/relegate, recompute tiers.

    Returns None without doing anything if a refresh is already running.
    """
    if not _lock.acquire(blocking=False):
        return None
    try:
        engine = engine or get_engine()
        init_db(engine)
        synced, note = _sync(engine, client_factory, today)
        as_of = yesterday() if today is None else today - timedelta(days=1)
        flags = detect(engine, as_of)
        pacts = score_all(engine, as_of)
        apply_league_moves(engine, as_of)  # results of ended matched pacts first
        tiers = compute_tiers(engine, as_of)
        report = RefreshReport(as_of, synced, note, flags, pacts, len(tiers))
        log.info("Refresh done: sync %s, pacts %s, tiers %s", note, pacts, len(tiers))
        return report
    finally:
        _lock.release()


def _loop(stop: threading.Event, every_s: float) -> None:
    if stop.wait(FIRST_REFRESH_DELAY_S):
        return
    while True:
        try:
            refresh()
        except Exception as exc:  # never let the timer thread die
            log.error("Refresh failed: %s", type(exc).__name__)
        if stop.wait(every_s):
            return


def start_background_refresh(every_s: float = REFRESH_EVERY_S) -> threading.Event:
    """Refresh now (after a short delay) and then every `every_s` seconds, in a daemon thread.

    Returns an Event: call .set() on it to stop the loop (e.g. at server shutdown).
    """
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop, every_s), name="biopact-refresh", daemon=True).start()
    return stop
