import pytest
from fastapi.testclient import TestClient

import configs
from sqlmodel import select

from DB.users_DB.models import Consent, User
from login_consent import passwords, service
from login_consent.models import Credential
from login_consent.db import session_scope
from pact_services.tests.helpers import add_user


PASSWORD = "correct horse battery"


def _signup(name, email=None, password=PASSWORD):
    return {"display_name": name, "email": email or f"{name.split()[0].lower()}@example.com",
            "password": password}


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
        me = client.post("/auth/signup", json=_signup("Ana")).json()
        assert me["display_name"] == "Ana" and me["needs_consent"] is True
        me = client.post("/auth/consent", json={"share_progress": True}).json()
        assert me["needs_consent"] is False
        assert client.get("/auth/me").json()["id"] == me["id"]
        client.post("/auth/logout")
        assert client.get("/auth/me").status_code == 401


def test_login_with_email_and_password():
    with _client() as client:
        ana = client.post("/auth/signup", json=_signup("Ana")).json()["id"]
        client.post("/auth/logout")
        bad = client.post("/auth/login", json={"email": "ana@example.com", "password": "wrong-password"})
        assert bad.status_code == 401 and bad.json()["detail"] == "That email and password don't match."
        unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
        assert unknown.json()["detail"] == bad.json()["detail"]  # no hint which emails exist
        assert client.get("/auth/me").status_code == 401
        me = client.post("/auth/login", json={"email": " ANA@example.com ", "password": PASSWORD}).json()
        assert me["id"] == ana and client.get("/auth/me").json()["id"] == ana


def test_signup_checks_email_password_and_duplicates():
    with _client() as client:
        assert client.post("/auth/signup", json=_signup("Ana", email="not-an-email")).status_code == 422
        assert client.post("/auth/signup", json=_signup("Ana", password="short")).status_code == 422
        assert client.post("/auth/signup", json=_signup("Ana")).status_code == 200
        again = client.post("/auth/signup", json=_signup("Other Ana", email="Ana@Example.com"))
        assert again.status_code == 422 and "already exists" in again.json()["detail"]
    with session_scope() as s:  # a failed signup leaves no user behind
        assert len(s.exec(select(User)).all()) == 1


def test_passwords_are_stored_hashed():
    with session_scope() as s:
        user = service.sign_up(s, "Ana", "ana@example.com", PASSWORD)
        cred = s.exec(select(Credential).where(Credential.user_id == user.id)).one()
        assert PASSWORD not in cred.password_hash and cred.password_hash.startswith("scrypt$")
        assert passwords.verify_password(PASSWORD, cred.password_hash)
        assert not passwords.verify_password("nope-nope", cred.password_hash)
        assert not passwords.verify_password(PASSWORD, "garbage")


def test_too_many_wrong_passwords_locks_that_email_for_a_while():
    with session_scope() as s:
        user = service.sign_up(s, "Ana", "ana@example.com", PASSWORD)
        for _ in range(service.MAX_FAILURES):
            with pytest.raises(service.LoginError):
                service.log_in(s, "ana@example.com", "wrong-password")
        with pytest.raises(service.LoginError, match="Too many tries"):
            service.log_in(s, "ana@example.com", PASSWORD)  # even the right one, for now
        service.clear_failures()
        assert service.log_in(s, "ana@example.com", PASSWORD) == user.id


def test_demo_accounts_only_for_demo_people_and_only_in_demo_mode(monkeypatch):
    with session_scope() as s:
        maya = add_user(s, "Maya (demo)")
        s.get(User, maya).sensorbio_user_id = "demo:maya"
        add_user(s, "Participant 7")  # a real participant: never gets a demo account
    with _client() as client:
        monkeypatch.setattr(configs, "DEMO_MODE", False)
        assert client.get("/auth/demo-accounts").status_code == 404
        assert client.get("/auth/demo-users").status_code in (404, 405)  # the old picker is gone
        assert client.post("/auth/demo-login", json={"user_id": maya}).status_code in (404, 405)
        monkeypatch.setattr(configs, "DEMO_MODE", True)
        demo = client.get("/auth/demo-accounts").json()
        assert demo == {"emails": ["maya@demo.biopact"], "password": service.DEMO_PASSWORD}
        me = client.post("/auth/login", json={"email": "maya@demo.biopact", "password": service.DEMO_PASSWORD})
        assert me.json()["id"] == maya


def test_full_pact_flow_through_the_api(monkeypatch):
    """Sign up, accept terms, start a friend pact, invite a friend, see the pact."""
    monkeypatch.setattr(configs, "DEMO_MODE", True)
    from pact_services.tests.helpers import add_rule
    with session_scope() as s:
        rule = add_rule(s)
    with _client() as ana, _client() as bo:
        for client, name in ((ana, "Ana"), (bo, "Bo")):
            client.post("/auth/signup", json=_signup(name))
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
