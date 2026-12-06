"""'Sync now' endpoints. Mount in the FastAPI app with app.include_router(router).

POST /api/sync starts a sync in the background (one at a time).
GET  /api/sync returns whether one is running and the last result (counts only).
"""
import logging
import threading
from dataclasses import asdict
from typing import Any, Optional

from fastapi import APIRouter

from data_sync.client import SensorBioClient
from data_sync.sync import SyncReport, sync_all
from DB.engine import get_engine, init_db

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sync", tags=["sync"])

_lock = threading.Lock()
_state: dict[str, Any] = {"running": False, "last_report": None, "last_error": None}


def _run() -> None:
    report: Optional[SyncReport] = None
    error: Optional[str] = None
    try:
        engine = get_engine()
        init_db(engine)
        with SensorBioClient.from_configs() as client:
            report = sync_all(engine, client)
    except Exception as exc:  # never let a background thread die silently
        # Type only: some exception messages can carry data values.
        log.error("Sync failed: %s", type(exc).__name__)
        error = "Sync failed. See server logs."
    with _lock:
        _state.update(running=False, last_report=asdict(report) if report else None,
                      last_error=error)


@router.post("", status_code=202)
def start_sync() -> dict[str, Any]:
    with _lock:
        if _state["running"]:
            return {"started": False, "reason": "A sync is already running."}
        _state["running"] = True
    threading.Thread(target=_run, name="sensorbio-sync", daemon=True).start()
    return {"started": True}


@router.get("")
def sync_status() -> dict[str, Any]:
    with _lock:
        return dict(_state)
