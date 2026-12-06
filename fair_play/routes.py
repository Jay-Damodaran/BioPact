"""Fair-play endpoints. Mount with app.include_router(fair_play.routes.router).

    GET  /fair-play/reasons                 report reasons (code -> label)
    POST /fair-play/reports                 {"pact_id", "reported_user_id", "reason"}
    GET  /fair-play/pacts/{pact_id}         "under review" per member (details only for yourself)
    POST /fair-play/flags/{flag_id}/resolve demo only (DEMO_MODE): clear a flag

The user is the X-User-Id header (our User.id) until the main app overrides
`current_user` with the login dependency, as it does for the other modules.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

import configs
from DB.engine import get_engine, session_scope
from fair_play import service

router = APIRouter(prefix="/fair-play", tags=["fair play"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Please log in first.")


class ReportBody(BaseModel):
    pact_id: int
    reported_user_id: int
    reason: str


@router.get("/reasons")
def list_reasons() -> dict[str, str]:
    return service.reasons()


@router.post("/reports")
def create_report(body: ReportBody, user_id: int = Depends(current_user)) -> dict:
    with session_scope(get_engine()) as session:
        try:
            result = service.report(session, body.pact_id, int(user_id), body.reported_user_id, body.reason)
        except service.FairPlayError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return {"report_id": result.report_id, "received": True}  # outcome isn't shown to the reporter


@router.get("/pacts/{pact_id}")
def pact_status(pact_id: int, user_id: int = Depends(current_user)) -> dict:
    with session_scope(get_engine()) as session:
        try:
            return {str(k): v for k, v in service.pact_status(session, pact_id, int(user_id)).items()}
        except service.FairPlayError as e:
            raise HTTPException(status_code=403, detail=str(e))


@router.post("/flags/{flag_id}/resolve")
def resolve_flag(flag_id: int, user_id: int = Depends(current_user)) -> dict:
    if not configs.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not available.")
    with session_scope(get_engine()) as session:
        if not service.resolve_flag(session, flag_id):
            raise HTTPException(status_code=404, detail="No such flag.")
    return {"resolved": True}
