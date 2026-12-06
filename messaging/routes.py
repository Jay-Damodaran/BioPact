"""HTTP endpoints for cheers. Live delivery uses Server-Sent Events (EventSource in the app)."""
import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from login_consent.db import session_scope
from login_consent.routes import current_user
from messaging import hub, service

router = APIRouter(prefix="/cheers", tags=["cheers"])


class CheerBody(BaseModel):
    pact_id: int
    to_user_id: int
    preset: Optional[str] = None
    text: Optional[str] = None


@router.get("/presets")
def presets():
    return [{"id": k, "text": v} for k, v in service.PRESETS.items()]


@router.post("")
def send(body: CheerBody, me: int = Depends(current_user)):
    try:
        with session_scope() as session:
            delivered = service.send_cheer(session, me, body.pact_id, body.to_user_id,
                                           body.preset, body.text)
    except service.CheerError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    return {"delivered_now": delivered}


@router.get("/stream")
async def stream(request: Request, me: int = Depends(current_user)):
    queue = hub.connect(me)

    async def events():
        try:
            while not await request.is_disconnected():
                try:
                    cheer = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    continue
                yield {"event": "cheer", "data": json.dumps(cheer)}
        finally:
            hub.disconnect(me, queue)

    return EventSourceResponse(events(), ping=20)
