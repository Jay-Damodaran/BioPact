"""'Sync now' endpoints. Mount in the FastAPI app with app.include_router(router).

POST /api/sync starts a refresh in the background: sync, then scoring and tiers
(data_sync.refresh). One at a time; the background timer shares the same lock.
GET  /api/sync returns whether one is running and the last result (counts only).

Both need a signed-in user: `current_user` reads X-User-Id until main.py overrides it
with the login dependency, as for the other modules.
"""
import logging
import threading
from dataclasses import asdict
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException

from data_sync.refresh import refresh

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sync", tags=["sync"])

_lock = threading.Lock()
_state: dict[str, Any] = {"running": False, "last_report": None, "last_error": None}


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Please log in first.")


def _run() -> None:
    report, error = None, None
    try:
        result = refresh()
        if result is None:
            error = "A refresh was already running."
        else:
            report = asdict(result)
    except Exception as exc:  # never let a background thread die silently
        # Type only: some exception messages can carry data values.
        log.error("Sync failed: %s", type(exc).__name__)
        error = "Sync failed. See server logs."
    with _lock:
        _state.update(running=False, last_report=report, last_error=error)


@router.post("", status_code=202)
def start_sync(_user: int = Depends(current_user)) -> dict[str, Any]:
    with _lock:
        if _state["running"]:
            return {"started": False, "reason": "A sync is already running."}
        _state["running"] = True
    threading.Thread(target=_run, name="sensorbio-sync", daemon=True).start()
    return {"started": True}


@router.get("")
def sync_status(_user: int = Depends(current_user)) -> dict[str, Any]:
    with _lock:
        return dict(_state)
