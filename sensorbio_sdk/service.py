"""The token exchange: our SDK key -> a single-use SensorBio SDK token.

POST {SENSORBIO_API_BASE}/sdk/v1/token with "Authorization: SDKKey sbsk_...", over HTTP/2.
Errors name the upstream status only: never the key, the token or the response body.
"""
import hashlib
from typing import Optional

import httpx

import configs

TOKEN_PATH = "/sdk/v1/token"


class SDKKeyMissing(Exception):
    """SENSORBIO_SDK_KEY isn't set on this server."""


class ExchangeFailed(Exception):
    def __init__(self, status: Optional[int]):
        self.status = status
        super().__init__(f"SensorBio token exchange failed (HTTP {status})")


def sdk_user_id(user_id: int) -> str:
    """Stable, opaque id for this person inside SensorBio (the SDK's client user id).

    SensorBio recommends an id that means nothing outside our app, and the same one every time,
    so the person signs back in to the same SensorBio account on every call.
    """
    digest = hashlib.sha256(f"biopact-sdk-user:{user_id}".encode()).hexdigest()[:24]
    return f"biopact-{digest}"


def mint_token(transport: Optional[httpx.BaseTransport] = None) -> dict:
    """A fresh single-use token. Never cache one: each is spent by one registerUser call."""
    key = configs.SENSORBIO_SDK_KEY
    if not key:
        raise SDKKeyMissing()
    try:
        with httpx.Client(base_url=configs.SENSORBIO_API_BASE, http2=True, timeout=15.0,
                          transport=transport) as http:
            response = http.post(TOKEN_PATH, json={},
                                 headers={"Authorization": f"SDKKey {key}", "Accept": "application/json"})
    except httpx.HTTPError:
        raise ExchangeFailed(None) from None
    if response.status_code != 200:
        raise ExchangeFailed(response.status_code)
    body = response.json()
    if not body.get("sdk_token") or not body.get("organization_id"):
        raise ExchangeFailed(response.status_code)
    return {"sdk_token": body["sdk_token"], "organization_id": body["organization_id"]}
