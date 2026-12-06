"""HTTP endpoint for the iPhone app's SensorBio SDK sign-in.

    POST /sdk/token   logged-in person -> {sdk_token, organization_id, sdk_user_id}

Who is signed in: main.py overrides current_user with the real login (cookie session).
The X-User-Id header below only exists for tests and for running this router on its own.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response

from sensorbio_sdk import service

router = APIRouter(prefix="/sdk", tags=["sensorbio sdk"])


def current_user(x_user_id: Optional[int] = Header(default=None)) -> int:
    if x_user_id is None:
        raise HTTPException(status_code=401, detail="Please log in first.")
    return x_user_id


@router.post("/token")
def token(response: Response, user_id: int = Depends(current_user)):
    try:
        minted = service.mint_token()
    except service.SDKKeyMissing:
        raise HTTPException(status_code=503, detail="The server has no SensorBio SDK key (SENSORBIO_SDK_KEY in .env).")
    except service.ExchangeFailed as e:
        raise HTTPException(status_code=502, detail=f"SensorBio didn't give a token (HTTP {e.status}).")
    response.headers["Cache-Control"] = "no-store"
    return {**minted, "sdk_user_id": service.sdk_user_id(user_id)}
