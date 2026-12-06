from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import Pact, PactMode
from user_defined_rewards import routes, service
from user_defined_rewards.service import MemberStanding, RewardError


def make_pact(engine, friend_reward_id=None) -> int:
    with Session(engine) as s:
        rule = GoalRule(goal_text="g", normalized_text="g", rule_json="{}")
        s.add(rule)
        s.flush()
        pact = Pact(goal_rule_id=rule.id, mode=PactMode.FRIENDS, creator_id=1, start_date=date(2026, 12, 1),
                    end_date=date(2026, 12, 7), reward_friend_id=friend_reward_id)
        s.add(pact)
        s.commit()
        return pact.id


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


def test_add_get_and_mine():
    r = service.add_reward(1, "  Winner picks   the restaurant ")
    assert r["text"] == "Winner picks the restaurant" and r["created_by"] == 1
    assert service.get_reward(r["id"])["text"] == r["text"]
    assert [x["id"] for x in service.my_rewards(1)] == [r["id"]] and service.my_rewards(2) == []
    with pytest.raises(RewardError):
        service.get_reward(999)


def test_resolve_gives_it_to_first_place(rewards_db):
    r = service.add_reward(1, "Winner picks the restaurant")
    pact_id = make_pact(rewards_db, r["id"])
    standings = [MemberStanding(user_id=2, place=1), MemberStanding(user_id=3, place=1),
                 MemberStanding(user_id=1, place=3), MemberStanding(user_id=4, place=None)]
    [out] = service.resolve(pact_id, standings)  # a tie at first place: both get it
    assert out.recipients == [2, 3] and out.text == "Winner picks the restaurant"


def test_resolve_accepts_settlements_call_shape(rewards_db):
    """pact_services.integrations passes the pact id and user ids as text."""
    r = service.add_reward(1, "Winner picks the playlist")
    pact_id = make_pact(rewards_db, r["id"])
    [out] = service.resolve(str(pact_id), [MemberStanding(user_id="2", place=1, beat_normal=True, team_won=False)])
    assert out.recipients == [2]
    assert service.resolve(make_pact(rewards_db), [MemberStanding(user_id=2, place=1)]) == []  # coupon pact


def test_only_author_removes_and_not_while_a_pact_uses_it(rewards_db):
    r = service.add_reward(1, "Lunch on me")
    with pytest.raises(RewardError):
        service.remove(r["id"], 2)
    used = service.add_reward(1, "Smoothies on me")
    make_pact(rewards_db, used["id"])
    with pytest.raises(RewardError):
        service.remove(used["id"], 1)
    service.remove(r["id"], 1)
    assert [x["id"] for x in service.my_rewards(1)] == [used["id"]]


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes(client):
    body = {"text": "Winner picks the restaurant"}
    assert client.post("/user-rewards", json=body).status_code == 401
    created = client.post("/user-rewards", json=body, headers={"X-User-Id": "1"}).json()
    assert client.post("/user-rewards", json={"text": "loser pays $5"}, headers={"X-User-Id": "1"}).status_code == 422
    assert client.get("/user-rewards/mine", headers={"X-User-Id": "1"}).json()[0]["id"] == created["id"]
    assert client.get(f"/user-rewards/{created['id']}").json()["text"] == body["text"]
    assert client.delete(f"/user-rewards/{created['id']}", headers={"X-User-Id": "2"}).status_code == 422
    assert client.delete(f"/user-rewards/{created['id']}", headers={"X-User-Id": "1"}).status_code == 200
