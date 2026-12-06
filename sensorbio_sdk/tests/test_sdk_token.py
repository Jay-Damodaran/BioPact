"""Token exchange tests. No network: SensorBio is a fake httpx transport."""
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import configs
from sensorbio_sdk import routes, service

KEY = "sbsk_test_key_never_logged"


def fake_sensorbio(status=200, body=None, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body if body is not None else
                              {"sdk_token": "sbst_one_use", "organization_id": "org-uuid",
                               "expires_in_seconds": 300})
    return httpx.MockTransport(handler)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(configs, "SENSORBIO_SDK_KEY", KEY)
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def use_transport(monkeypatch, transport):
    real = service.mint_token
    monkeypatch.setattr(service, "mint_token", lambda: real(transport=transport))


def test_mint_sends_the_key_only_to_sensorbio_and_returns_two_fields(monkeypatch):
    monkeypatch.setattr(configs, "SENSORBIO_SDK_KEY", KEY)
    seen = []
    minted = service.mint_token(transport=fake_sensorbio(seen=seen))
    assert minted == {"sdk_token": "sbst_one_use", "organization_id": "org-uuid"}
    [request] = seen
    assert request.method == "POST" and request.url.path == "/sdk/v1/token"
    assert request.headers["Authorization"] == f"SDKKey {KEY}"


def test_route_needs_login(client):
    assert client.post("/sdk/token").status_code == 401


def test_route_returns_token_and_stable_opaque_user_id(client, monkeypatch):
    use_transport(monkeypatch, fake_sensorbio())
    first = client.post("/sdk/token", headers={"X-User-Id": "7"})
    assert first.status_code == 200
    assert first.headers["Cache-Control"] == "no-store"
    body = first.json()
    assert body["sdk_token"] == "sbst_one_use" and body["organization_id"] == "org-uuid"
    again = client.post("/sdk/token", headers={"X-User-Id": "7"}).json()
    other = client.post("/sdk/token", headers={"X-User-Id": "8"}).json()
    assert body["sdk_user_id"] == again["sdk_user_id"] != other["sdk_user_id"]
    assert body["sdk_user_id"].startswith("biopact-") and len(body["sdk_user_id"]) == 32  # opaque hash
    assert KEY not in first.text


def test_missing_key_is_a_clear_503(client, monkeypatch):
    monkeypatch.setattr(configs, "SENSORBIO_SDK_KEY", None)
    response = client.post("/sdk/token", headers={"X-User-Id": "1"})
    assert response.status_code == 503 and "SENSORBIO_SDK_KEY" in response.json()["detail"]


def test_upstream_failure_reports_status_only(client, monkeypatch):
    use_transport(monkeypatch, fake_sensorbio(status=401, body={"detail": "bad key " + KEY}))
    response = client.post("/sdk/token", headers={"X-User-Id": "1"})
    assert response.status_code == 502 and "401" in response.json()["detail"]
    assert KEY not in response.text and "bad key" not in response.text
