import pytest
from fastapi.testclient import TestClient

import configs
from DB.users_DB.models import Consent
from login_consent import service
from login_consent.db import session_scope
from pact_services.tests.helpers import add_user


def _client():
    from main import app
    return TestClient(app)


def test_display_names_are_cleaned_and_checked():
    assert service.clean_display_name("  Ana   B ") == "Ana B"
    with pytest.raises(service.LoginError):
        service.clean_display_name("   ")
    with pytest.raises(service.LoginError):
        service.clean_display_name("x" * 41)


def test_consent_needs_progress_sharing_and_current_terms():
    with session_scope() as s:
        ana = add_user(s, consent=False)
        assert not service.has_consented(s, ana)
        with pytest.raises(service.LoginError):
            service.record_consent(s, ana, share_progress=False, share_raw_values=False)
        s.add(Consent(user_id=ana, terms_version="old", share_progress=True))
        s.flush()
        assert not service.has_consented(s, ana)  # terms changed since
        service.record_consent(s, ana, share_progress=True, share_raw_values=False)
        assert service.has_consented(s, ana)
        assert not service.shares_raw_values(s, ana)


def test_signup_consent_and_logout_through_the_api():
    with _client() as client:
        assert client.get("/auth/me").status_code == 401
        me = client.post("/auth/signup", json={"display_name": "Ana"}).json()
        assert me["display_name"] == "Ana" and me["needs_consent"] is True
        me = client.post("/auth/consent", json={"share_progress": True}).json()
        assert me["needs_consent"] is False
        assert client.get("/auth/me").json()["id"] == me["id"]
        client.post("/auth/logout")
        assert client.get("/auth/me").status_code == 401


def test_demo_login_only_in_demo_mode(monkeypatch):
    with session_scope() as s:
        ana = add_user(s)
    with _client() as client:
        monkeypatch.setattr(configs, "DEMO_MODE", False)
        assert client.get("/auth/demo-users").status_code == 404
        monkeypatch.setattr(configs, "DEMO_MODE", True)
        assert client.get("/auth/demo-users").json() == [{"id": ana, "display_name": "Ana"}]
        assert client.post("/auth/demo-login", json={"user_id": ana}).json()["id"] == ana


def test_full_pact_flow_through_the_api(monkeypatch):
    """Sign up, accept terms, start a friend pact, invite a friend, see the pact."""
    monkeypatch.setattr(configs, "DEMO_MODE", True)
    from pact_services.tests.helpers import add_rule
    with session_scope() as s:
        rule = add_rule(s)
    with _client() as ana, _client() as bo:
        for client, name in ((ana, "Ana"), (bo, "Bo")):
            client.post("/auth/signup", json={"display_name": name})
            client.post("/auth/consent", json={"share_progress": True})

        pact = ana.post("/pacts", json={"goal_rule_id": rule, "mode": "friends"}).json()
        assert pact["status"] == "open" and pact["can_invite"]
        code = ana.post(f"/pacts/{pact['id']}/invites").json()["code"]

        assert bo.get(f"/pacts/{pact['id']}").status_code == 404  # not a member yet
        preview = bo.get(f"/invites/{code}").json()
        assert preview["member_names"] == ["Ana"] and "members" not in preview
        joined = bo.post(f"/invites/{code}/accept").json()
        assert joined["member_count"] == 2

        mine = ana.get("/pacts/mine").json()
        assert [p["id"] for p in mine] == [pact["id"]]
        assert ana.post(f"/demo/pacts/{pact['id']}/end").status_code == 200
        assert ana.get(f"/pacts/{pact['id']}").json()["status"] == "ended"
