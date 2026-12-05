import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from user_defined_rewards import routes, service
from user_defined_rewards.service import MemberStanding, RewardError


@pytest.mark.parametrize("text", [
    "Loser pays $20", "winner gets 10 bucks", "bet you can't", "venmo the winner", "loser takes shots",
    "loser chugs a beer", "skip a meal", "ab",
])
def test_bad_text_rejected(text):
    with pytest.raises(RewardError):
        service.validate_text(text)


@pytest.mark.parametrize("text", [
    "Winner picks the restaurant", "Everyone gets fast food together", "Loser picks the playlist",
    "Winner gets an espresso shot on us", "Team lunch if we all make it",
])
def test_friendly_text_allowed(text):
    assert service.validate_text(text) == text


def test_applies_to_matches_kind():
    with pytest.raises(RewardError):
        service.add_reward("p1", "u1", "forfeit", "Pick the playlist", "top_finisher")
    with pytest.raises(RewardError):
        service.add_reward("p1", "u1", "reward", "Lunch on me", "everyone_who_missed")


def test_max_three_per_pact():
    for i in range(3):
        service.add_reward("p1", "u1", "reward", f"Lunch number {'abc'[i]}", "top_finisher")
    with pytest.raises(RewardError):
        service.add_reward("p1", "u1", "reward", "One more lunch", "top_finisher")


def test_resolve():
    service.add_reward("p1", "u1", "reward", "Winner picks the restaurant", "top_finisher")
    service.add_reward("p1", "u2", "reward", "Smoothies for everyone who beat their normal",
                       "everyone_who_beat_their_normal")
    forfeit = service.add_reward("p1", "u1", "forfeit", "Pick the playlist next week", "everyone_who_missed")
    service.accept(forfeit["id"], "u3")
    standings = [
        MemberStanding(user_id="u1", completion_pct=1.0, beat_normal=True, team_won=False),
        MemberStanding(user_id="u2", completion_pct=1.0, beat_normal=False, team_won=False),
        MemberStanding(user_id="u3", completion_pct=0.6, beat_normal=False, team_won=False),
        MemberStanding(user_id="u4", completion_pct=0.4, beat_normal=False, team_won=False),
    ]
    out = {o.text: o.recipients for o in service.resolve("p1", standings)}
    assert out["Winner picks the restaurant"] == ["u1", "u2"]  # a tie: both get it
    assert out["Smoothies for everyone who beat their normal"] == ["u1"]
    # u2 and u4 missed but never opted in; u1 opted in but beat their normal
    assert out["Pick the playlist next week"] == ["u3"]


def test_team_reward():
    service.add_reward("p1", "u1", "reward", "Team lunch if we all make it", "whole_group_if_team_wins")
    lost = [MemberStanding(user_id="u1", completion_pct=1, beat_normal=True, team_won=False)]
    assert service.resolve("p1", lost)[0].recipients == []
    won = [MemberStanding(user_id=u, completion_pct=1, beat_normal=True, team_won=True) for u in ("u1", "u2")]
    assert service.resolve("p1", won)[0].recipients == ["u1", "u2"]


def test_only_creator_removes():
    r = service.add_reward("p1", "u1", "reward", "Lunch on me", "top_finisher")
    with pytest.raises(RewardError):
        service.remove(r["id"], "u2")
    service.remove(r["id"], "u1")
    assert service.list_rewards("p1") == []


def test_membership_check_when_pact_services_has_it(monkeypatch):
    fake = types.SimpleNamespace(is_member=lambda pact_id, user_id: user_id == "member")
    monkeypatch.setattr(service, "_membership_checker", lambda: fake.is_member)
    with pytest.raises(RewardError):
        service.add_reward("p1", "stranger", "reward", "Lunch on me", "top_finisher")
    assert service.add_reward("p1", "member", "reward", "Lunch on me", "top_finisher")["id"]


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes(client):
    body = {"pact_id": "p1", "kind": "reward", "text": "Winner picks the restaurant", "applies_to": "top_finisher"}
    assert client.post("/user-rewards", json=body).status_code == 401
    created = client.post("/user-rewards", json=body, headers={"X-User-Id": "u1"}).json()
    bad = dict(body, text="loser pays $5")
    assert client.post("/user-rewards", json=bad, headers={"X-User-Id": "u1"}).status_code == 422
    assert client.get("/user-rewards", params={"pact_id": "p1"}).json()[0]["id"] == created["id"]
    assert client.delete(f"/user-rewards/{created['id']}", headers={"X-User-Id": "u2"}).status_code == 422
    assert client.delete(f"/user-rewards/{created['id']}", headers={"X-User-Id": "u1"}).status_code == 200
