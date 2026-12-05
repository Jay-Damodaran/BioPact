from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import configs
from coupon_catalog import routes, service
from coupon_catalog.reward_rules import MemberResult, earned_reward
from coupon_catalog.store import Offer, get_engine


def result(user="u1", pact="p1", category="sleep", completed=True, beat=False, comebacks=0, days=7,
           promoted=False) -> MemberResult:
    return MemberResult(user_id=user, pact_id=pact, category=category, completed=completed, beat_normal=beat,
                        comeback_days=comebacks, days_with_data=days, promoted=promoted)


def test_reward_priority_and_minimum_data():
    assert earned_reward(result(promoted=True, beat=True)) == "promotion"
    assert earned_reward(result(beat=True)) == "beat_normal"
    assert earned_reward(result()) == "completion"
    assert earned_reward(result(completed=False, comebacks=2)) == "comeback"
    assert earned_reward(result(completed=False)) is None
    assert earned_reward(result(days=3)) is None  # too little data


def test_seed_is_idempotent():
    assert service.seed_offers() == 0
    assert len(service.list_offers()) == 6


def test_offer_matches_goal_category():
    coupon = service.issue_reward(result(category="sleep"))
    service.reveal(coupon["id"], "u1")
    revealed = service.wallet("u1")[0]
    assert revealed["offer"]["sponsor"] == "Placeholder Sleep Co."
    assert revealed["code"].startswith("SLEEP-")


def test_reward_type_filters_offers():
    # SensorBio's offer is only for beating your normal or moving up a tier
    beat = service.issue_reward(result(user="a", category="movement", beat=True))
    plain = service.issue_reward(result(user="b", category="stress"))
    for c, user in ((beat, "a"), (plain, "b")):
        service.reveal(c["id"], user)
    sponsors = {service.wallet("a")[0]["offer"]["sponsor"], service.wallet("b")[0]["offer"]["sponsor"]}
    assert sponsors == {"Placeholder Running Gear", "Placeholder Recovery Studio"}
    promoted = service.issue_reward(result(user="c", category="sleep", promoted=True, pact="p2"))
    service.reveal(promoted["id"], "c")
    assert service.wallet("c")[0]["offer"]["sponsor"] in {"Placeholder Sleep Co.", "SensorBio"}


def test_one_coupon_per_member_per_pact():
    first = service.issue_reward(result())
    second = service.issue_reward(result())
    assert first["id"] == second["id"]
    assert len(service.wallet("u1")) == 1
    assert service.issue_reward(result(pact="p2"))["id"] != first["id"]


def test_no_reward_no_coupon():
    assert service.issue_reward(result(completed=False)) is None
    assert service.wallet("u1") == []


def test_surprise_until_revealed_and_owner_only():
    coupon = service.issue_reward(result())
    hidden = service.wallet("u1")[0]
    assert hidden["revealed"] is False and "code" not in hidden and "teaser" in hidden
    with pytest.raises(service.CouponError):
        service.reveal(coupon["id"], "someone_else")
    with pytest.raises(service.CouponError):
        service.redeem(coupon["id"], "u1")  # open it first
    shown = service.reveal(coupon["id"], "u1")
    assert shown["revealed"] is True and shown["code"]
    assert service.redeem(coupon["id"], "u1")["redeemed"] is True


def test_sold_out_and_expired_offers_are_skipped():
    with Session(get_engine()) as s:
        for o in s.exec(select(Offer).where(Offer.category == "sleep")).all():
            o.quantity_left = 0
            s.add(o)
        smoothie = s.exec(select(Offer).where(Offer.code_prefix == "SIP")).one()
        smoothie.expires_on = date.today() - timedelta(days=1)
        s.add(smoothie)
        s.commit()
    assert service.issue_reward(result(category="sleep")) is None


def test_quantity_counts_down():
    with Session(get_engine()) as s:
        o = s.exec(select(Offer).where(Offer.code_prefix == "SLEEP")).one()
        o.quantity_left = 1
        s.add(o)
        s.commit()
    service.issue_reward(result(user="a"))
    with Session(get_engine()) as s:
        assert s.exec(select(Offer).where(Offer.code_prefix == "SLEEP")).one().quantity_left == 0


def test_sponsor_stats_hide_small_counts_and_people():
    for i in range(6):
        c = service.issue_reward(result(user=f"u{i}"))
        if i < 2:
            service.reveal(c["id"], f"u{i}")
            service.redeem(c["id"], f"u{i}")
    stats = service.sponsor_stats("Placeholder Sleep Co.")
    row = stats["offers"][0]
    assert row["issued"] == 6 and row["redeemed"] == "<5"
    assert "u0" not in str(stats) and "p1" not in str(stats)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes(client, monkeypatch):
    assert client.get("/coupons/wallet").status_code == 401
    assert len(client.get("/coupons/offers", params={"category": "sleep"}).json()) == 3  # sleep + 2 "any"
    payload = result().model_dump()
    assert client.post("/coupons/demo-drop", json=payload).status_code == 404  # demo mode off
    monkeypatch.setattr(configs, "DEMO_MODE", True)
    coupon = client.post("/coupons/demo-drop", json=payload).json()
    headers = {"X-User-Id": "u1"}
    assert client.post(f"/coupons/{coupon['id']}/redeem", headers=headers).status_code == 409
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers=headers).json()["code"]
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers={"X-User-Id": "u2"}).status_code == 404
    assert client.get("/coupons/wallet", headers=headers).json()[0]["revealed"] is True
