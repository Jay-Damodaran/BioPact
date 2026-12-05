from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import configs
from coupon_catalog import routes, service
from coupon_catalog.reward_rules import PactOutcome, Winner, eligible
from coupon_catalog.store import Offer, get_engine


def outcome(winners=("u1",), pact="p1", category="sleep", choice="surprise", offer_id=None, days=7) -> PactOutcome:
    return PactOutcome(pact_id=pact, category=category, reward_choice=choice, offer_id=offer_id,
                       winners=[Winner(user_id=w, days_with_data=days) for w in winners])


def offer_id(prefix: str) -> int:
    with Session(get_engine()) as s:
        return s.exec(select(Offer).where(Offer.code_prefix == prefix)).one().id


def test_eligibility():
    assert eligible(outcome(winners=("a", "b", "a"))) == ["a", "b"]  # ties share first; no duplicates
    assert eligible(outcome(days=3)) == []  # too little data to win


def test_seed_is_idempotent():
    assert service.seed_offers() == 0
    assert len(service.list_offers()) == 6


def test_surprise_fits_the_goal_and_stays_hidden():
    [coupon] = service.issue_rewards(outcome(category="sleep"))
    assert coupon["revealed"] is False and "code" not in coupon and coupon["reason"] == "first place"
    opened = service.reveal(coupon["id"], "u1")
    assert opened["offer"]["sponsor"] == "Placeholder Sleep Co."
    assert opened["code"].startswith("SLEEP-")


def test_chosen_offer_is_known_up_front():
    sb = offer_id("SB")
    assert service.check_offer_choice(sb)["sponsor"] == "SensorBio"
    [coupon] = service.issue_rewards(outcome(category="movement", choice="chosen", offer_id=sb))
    assert coupon["revealed"] is True and coupon["reward_type"] == "chosen"
    assert coupon["offer"]["sponsor"] == "SensorBio" and coupon["code"].startswith("SB-")


def test_chosen_offer_that_sold_out_falls_back_to_surprise():
    sb = offer_id("SB")
    with Session(get_engine()) as s:
        o = s.get(Offer, sb)
        o.quantity_left = 0
        s.add(o)
        s.commit()
    with pytest.raises(service.CouponError):
        service.check_offer_choice(sb)
    [coupon] = service.issue_rewards(outcome(category="movement", choice="chosen", offer_id=sb))
    assert coupon["reward_type"] == "surprise" and coupon["revealed"] is False


def test_ties_each_get_a_coupon_once():
    issued = service.issue_rewards(outcome(winners=("a", "b")))
    assert sorted(c["user_id"] for c in issued) == ["a", "b"]
    again = service.issue_rewards(outcome(winners=("a", "b")))
    assert [c["id"] for c in again] == [c["id"] for c in issued]  # one per member per pact
    assert len(service.wallet("a")) == 1


def test_owner_only_and_redeem_after_reveal():
    [coupon] = service.issue_rewards(outcome())
    with pytest.raises(service.CouponError):
        service.reveal(coupon["id"], "someone_else")
    with pytest.raises(service.CouponError):
        service.redeem(coupon["id"], "u1")  # open it first
    service.reveal(coupon["id"], "u1")
    assert service.redeem(coupon["id"], "u1")["redeemed"] is True


def test_nothing_usable_means_no_coupon():
    with Session(get_engine()) as s:
        for o in s.exec(select(Offer)).all():
            if o.category in ("sleep", "any"):
                o.expires_on = date.today() - timedelta(days=1)
                s.add(o)
        s.commit()
    assert service.issue_rewards(outcome(category="sleep")) == []


def test_quantity_counts_down():
    sleep = offer_id("SLEEP")
    with Session(get_engine()) as s:
        o = s.get(Offer, sleep)
        o.quantity_left = 1
        s.add(o)
        s.commit()
    service.issue_rewards(outcome())
    with Session(get_engine()) as s:
        assert s.get(Offer, sleep).quantity_left == 0


def test_sponsor_stats_hide_small_counts_and_people():
    for i in range(6):
        [c] = service.issue_rewards(outcome(winners=(f"u{i}",), pact=f"p{i}"))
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
    assert client.get(f"/coupons/offers/{offer_id('SB')}").json()["sponsor"] == "SensorBio"
    assert client.get("/coupons/offers/999").status_code == 404
    payload = outcome().model_dump()
    assert client.post("/coupons/demo-drop", json=payload).status_code == 404  # demo mode off
    monkeypatch.setattr(configs, "DEMO_MODE", True)
    [coupon] = client.post("/coupons/demo-drop", json=payload).json()
    headers = {"X-User-Id": "u1"}
    assert client.post(f"/coupons/{coupon['id']}/redeem", headers=headers).status_code == 409
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers=headers).json()["code"]
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers={"X-User-Id": "u2"}).status_code == 404
    assert client.get("/coupons/wallet", headers=headers).json()[0]["revealed"] is True
