from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import configs
from coupon_catalog import routes, service
from coupon_catalog.reward_rules import PactOutcome, Winner, eligible
from coupon_catalog.store import Coupon, OfferTerms, get_engine


def outcome(winners=(1,), pact=1, category="sleep", coupon_id=None, hidden=False, days=7) -> PactOutcome:
    return PactOutcome(pact_id=pact, category=category, reward_coupon_id=coupon_id, reward_is_surprise=hidden,
                       winners=[Winner(user_id=w, days_with_data=days) for w in winners])


def offer_id(prefix: str) -> int:
    with Session(get_engine()) as s:
        return s.exec(select(OfferTerms).where(OfferTerms.code_prefix == prefix)).one().coupon_id


def set_terms(coupon_id: int, **values) -> None:
    with Session(get_engine()) as s:
        terms = s.get(OfferTerms, coupon_id)
        for k, v in values.items():
            setattr(terms, k, v)
        s.add(terms)
        s.commit()


def test_eligibility():
    assert eligible(outcome(winners=(1, 2, 1))) == [1, 2]  # ties share first; no duplicates
    assert eligible(outcome(days=3)) == []  # too little data to win


def test_seed_is_idempotent():
    assert service.seed_offers() == 0
    assert len(service.list_offers()) == 6


def test_surprise_fits_the_goal_and_stays_hidden():
    [coupon] = service.issue_rewards(outcome(category="sleep"))
    assert coupon["revealed"] is False and "code" not in coupon and coupon["reason"] == "first place"
    opened = service.reveal(coupon["id"], 1)
    assert opened["offer"]["sponsor"] == "Placeholder Sleep Co."
    assert opened["code"].startswith("SLEEP-")


def test_chosen_offer_is_known_up_front():
    sb = offer_id("SB")
    assert service.check_offer_choice(sb)["sponsor"] == "SensorBio"
    [coupon] = service.issue_rewards(outcome(category="movement", coupon_id=sb))
    assert coupon["revealed"] is True and coupon["reward_type"] == "chosen"
    assert coupon["offer"]["sponsor"] == "SensorBio" and coupon["code"].startswith("SB-")


def test_chosen_offer_can_be_kept_hidden():
    sb = offer_id("SB")
    [coupon] = service.issue_rewards(outcome(category="movement", coupon_id=sb, hidden=True))
    assert coupon["reward_type"] == "chosen" and coupon["revealed"] is False
    assert service.reveal(coupon["id"], 1)["offer"]["sponsor"] == "SensorBio"


def test_chosen_offer_that_sold_out_falls_back_to_surprise():
    sb = offer_id("SB")
    set_terms(sb, quantity_left=0)
    with pytest.raises(service.CouponError):
        service.check_offer_choice(sb)
    [coupon] = service.issue_rewards(outcome(category="movement", coupon_id=sb))
    assert coupon["reward_type"] == "surprise" and coupon["revealed"] is False


def test_ties_each_get_a_coupon_once():
    issued = service.issue_rewards(outcome(winners=(1, 2)))
    assert sorted(c["user_id"] for c in issued) == [1, 2]
    again = service.issue_rewards(outcome(winners=(1, 2)))
    assert [c["id"] for c in again] == [c["id"] for c in issued]  # one per member per pact
    assert len(service.wallet(1)) == 1


def test_owner_only_and_redeem_after_reveal():
    [coupon] = service.issue_rewards(outcome())
    with pytest.raises(service.CouponError):
        service.reveal(coupon["id"], 2)
    with pytest.raises(service.CouponError):
        service.redeem(coupon["id"], 1)  # open it first
    service.reveal(coupon["id"], 1)
    assert service.redeem(coupon["id"], 1)["redeemed"] is True


def test_nothing_usable_means_no_coupon():
    with Session(get_engine()) as s:
        ids = [c.id for c in s.exec(select(Coupon)).all() if c.goal_tags in ("sleep", "any")]
    for cid in ids:
        set_terms(cid, expires_on=date.today() - timedelta(days=1))
    assert service.issue_rewards(outcome(category="sleep")) == []


def test_quantity_counts_down():
    sleep = offer_id("SLEEP")
    set_terms(sleep, quantity_left=1)
    service.issue_rewards(outcome())
    with Session(get_engine()) as s:
        assert s.get(OfferTerms, sleep).quantity_left == 0


def test_sponsor_stats_hide_small_counts_and_people():
    for i in range(1, 7):
        [c] = service.issue_rewards(outcome(winners=(i,), pact=i))
        if i < 3:
            service.reveal(c["id"], i)
            service.redeem(c["id"], i)
    stats = service.sponsor_stats("Placeholder Sleep Co.")
    row = stats["offers"][0]
    assert row["issued"] == 6 and row["redeemed"] == "<5"
    assert "user" not in str(stats) and "pact" not in str(stats)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes(client, monkeypatch):
    monkeypatch.setattr(configs, "DEMO_MODE", False)  # whatever .env says
    assert client.get("/coupons/wallet").status_code == 401
    assert len(client.get("/coupons/offers", params={"category": "sleep"}).json()) == 3  # sleep + 2 "any"
    assert client.get(f"/coupons/offers/{offer_id('SB')}").json()["sponsor"] == "SensorBio"
    assert client.get("/coupons/offers/999").status_code == 404
    payload = outcome().model_dump()
    assert client.post("/coupons/demo-drop", json=payload).status_code == 404  # demo mode off
    monkeypatch.setattr(configs, "DEMO_MODE", True)
    [coupon] = client.post("/coupons/demo-drop", json=payload).json()
    headers = {"X-User-Id": "1"}
    assert client.post(f"/coupons/{coupon['id']}/redeem", headers=headers).status_code == 409
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers=headers).json()["code"]
    assert client.post(f"/coupons/{coupon['id']}/reveal", headers={"X-User-Id": "2"}).status_code == 404
    assert client.get("/coupons/wallet", headers=headers).json()[0]["revealed"] is True


def test_accepts_settlements_older_field_names():
    """pact_services.integrations sends reward_choice/offer_id and ids as text."""
    sb = offer_id("SB")
    old = PactOutcome(pact_id="2", category="movement", reward_choice="chosen", offer_id=sb,
                      winners=[Winner(user_id="3", days_with_data=5)])
    [coupon] = service.issue_rewards(old)
    assert coupon["reward_type"] == "chosen" and coupon["user_id"] == 3
    assert len(service.wallet("3")) == 1  # main.py passes the user id as text


def test_inside_settlements_session_nothing_is_committed(coupons_db):
    with Session(coupons_db) as s:
        [coupon] = service.issue_rewards(outcome(), session=s)
        assert coupon["reason"] == "first place"
        s.rollback()  # settlement failed later: the coupon goes too
    assert service.wallet(1) == []


def test_friend_reward_pact_gets_no_coupon(coupons_db):
    from DB.coupons_DB.models import FriendReward
    from DB.pacts_DB.models import Pact

    with Session(coupons_db) as s:
        reward = FriendReward(description="Winner picks lunch", created_by=1)
        s.add(reward)
        s.flush()
        pact = s.get(Pact, 1)
        pact.reward_friend_id = reward.id
        s.add(pact)
        s.commit()
    assert service.issue_rewards(outcome(pact=1)) == []
