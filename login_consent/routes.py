"""HTTP endpoints for login and consent. No logic here: it lives in service.py.

Each endpoint opens its own session and commits before replying.
"""
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlmodel import Session

import configs
from login_consent import service, sessions
from login_consent.db import session_scope

router = APIRouter(prefix="/auth", tags=["login"])


def current_user(biopact_session: str | None = Cookie(default=None)) -> int:
    """FastAPI dependency: the logged-in user's ID, or 401."""
    user_id = sessions.user_for(biopact_session)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Please log in first.")
    return user_id


def _set_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(sessions.COOKIE_NAME, sessions.start(user_id),
                        httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)


def _me(session: Session, user_id: int) -> dict:
    user = service.get_user(session, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in first.")
    consent = service.latest_consent(session, user_id)
    return {
        "id": user.id,
        "display_name": user.display_name,
        "has_sensorbio": user.sensorbio_user_id is not None,
        "needs_consent": not service.has_consented(session, user_id),
        "share_raw_values": bool(consent and consent.share_raw_values),
        "demo_mode": configs.DEMO_MODE,
    }


class SignupBody(BaseModel):
    display_name: str
    email: str
    password: str


class LoginBody(BaseModel):
    email: str
    password: str


class ConsentBody(BaseModel):
    share_progress: bool = True
    share_raw_values: bool = False


@router.post("/signup")
def signup(body: SignupBody, response: Response):
    with session_scope() as session:
        try:
            user = service.sign_up(session, body.display_name, body.email, body.password)
        except service.LoginError as e:
            raise HTTPException(status_code=422, detail=str(e))
        result = _me(session, user.id)
    _set_cookie(response, result["id"])
    return result


@router.post("/login")
def login(body: LoginBody, response: Response):
    with session_scope() as session:
        try:
            user_id = service.log_in(session, body.email, body.password)
        except service.LoginError as e:
            raise HTTPException(status_code=401, detail=str(e))
        result = _me(session, user_id)
    _set_cookie(response, user_id)
    return result


@router.get("/demo-accounts")
def demo_accounts():
    """Demo mode only: the demo people's emails and their shared demo password, for the login screen."""
    if not configs.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not available.")
    with session_scope() as session:
        return {"emails": service.ensure_demo_accounts(session), "password": service.DEMO_PASSWORD}


@router.post("/logout")
def logout(response: Response, biopact_session: str | None = Cookie(default=None)):
    sessions.end(biopact_session)
    response.delete_cookie(sessions.COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
def me(user_id: int = Depends(current_user)):
    with session_scope() as session:
        return _me(session, user_id)


@router.get("/terms")
def terms():
    return {"version": service.TERMS_VERSION, "points": service.TERMS}


@router.post("/consent")
def consent(body: ConsentBody, user_id: int = Depends(current_user)):
    with session_scope() as session:
        try:
            service.record_consent(session, user_id, body.share_progress, body.share_raw_values)
        except service.LoginError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return _me(session, user_id)
