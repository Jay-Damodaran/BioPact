"""HTTP endpoints for coupons. Mount with: app.include_router(coupon_catalog.routes.router)

    GET  /coupons/offers?category=sleep        public catalogue (no codes): the "choose a reward" list
    GET  /coupons/offers/{offer_id}            check a chosen offer is still available (pact creation;
                                               offer_id is the Coupon.id stored as Pact.reward_coupon_id)
    GET  /coupons/wallet                       the signed-in member's coupons
    POST /coupons/{coupon_id}/reveal           open a surprise reward
    POST /coupons/{coupon_id}/redeem           "Use coupon"
    GET  /coupons/sponsors/{sponsor}/stats     totals only, small counts hidden
    POST /coupons/demo-drop                    DEMO_MODE only: PactOutcome -> coupons, on cue

Who is signed in: the X-User-Id header for now (the pick-your-name login). When
login_consent has a real login, override it in the main app:
    app.dependency_overrides[coupon_catalog.routes.current_user] = login_consent.<its dependency>
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException

import configs
from coupon_catalog import service
from coupon_catalog.reward_rules import PactOutcome

router = APIRouter(prefix="/coupons", tags=["coupons"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    # main.py overrides this with the logged-in user; services accept the id as int or text
    try:
        return int(x_user_id)  # our User.id
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Pick who you are first.")


@router.get("/offers")
def offers(category: Optional[str] = None):
    return service.list_offers(category)


@router.get("/offers/{offer_id}")
def offer(offer_id: int):
    try:
        return service.check_offer_choice(offer_id)
    except service.CouponError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/wallet")
def wallet(user_id: int = Depends(current_user)):
    return service.wallet(user_id)


@router.post("/{coupon_id}/reveal")
def reveal(coupon_id: int, user_id: int = Depends(current_user)):
    try:
        return service.reveal(coupon_id, user_id)
    except service.CouponError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{coupon_id}/redeem")
def redeem(coupon_id: int, user_id: int = Depends(current_user)):
    try:
        return service.redeem(coupon_id, user_id)
    except service.CouponError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/sponsors/{sponsor}/stats")
def sponsor_stats(sponsor: str):
    return service.sponsor_stats(sponsor)


@router.post("/demo-drop")
def demo_drop(outcome: PactOutcome):
    """Lets the presenter end a pact's rewards on cue. Disabled unless DEMO_MODE=true."""
    if not configs.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not found.")
    issued = service.issue_rewards(outcome)
    if not issued:
        raise HTTPException(status_code=422, detail="No winner qualifies for a reward.")
    return issued
