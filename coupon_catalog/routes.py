"""HTTP endpoints for coupons. Mount with: app.include_router(coupon_catalog.routes.router)

    GET  /coupons/offers?category=sleep        public catalogue (no codes)
    GET  /coupons/wallet                       the signed-in member's coupons
    POST /coupons/{coupon_id}/reveal           open a surprise reward
    POST /coupons/{coupon_id}/redeem           "Use coupon"
    GET  /coupons/sponsors/{sponsor}/stats     totals only, small counts hidden
    POST /coupons/demo-drop                    DEMO_MODE only: trigger a reward on stage

Who is signed in: the X-User-Id header for now (the pick-your-name login). When
login_consent has a real login, override it in the main app:
    app.dependency_overrides[coupon_catalog.routes.current_user] = login_consent.<its dependency>
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException

import configs
from coupon_catalog import service
from coupon_catalog.reward_rules import MemberResult

router = APIRouter(prefix="/coupons", tags=["coupons"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> str:
    if not x_user_id:
        raise HTTPException(status_code=401, detail="Pick who you are first.")
    return x_user_id


@router.get("/offers")
def offers(category: Optional[str] = None):
    return service.list_offers(category)


@router.get("/wallet")
def wallet(user_id: str = Depends(current_user)):
    return service.wallet(user_id)


@router.post("/{coupon_id}/reveal")
def reveal(coupon_id: int, user_id: str = Depends(current_user)):
    try:
        return service.reveal(coupon_id, user_id)
    except service.CouponError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{coupon_id}/redeem")
def redeem(coupon_id: int, user_id: str = Depends(current_user)):
    try:
        return service.redeem(coupon_id, user_id)
    except service.CouponError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/sponsors/{sponsor}/stats")
def sponsor_stats(sponsor: str):
    return service.sponsor_stats(sponsor)


@router.post("/demo-drop")
def demo_drop(result: MemberResult):
    """Lets the presenter trigger a reward on cue. Disabled unless DEMO_MODE=true."""
    if not configs.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not found.")
    issued = service.issue_reward(result)
    if issued is None:
        raise HTTPException(status_code=422, detail="This result doesn't earn a reward.")
    return issued
