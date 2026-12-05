"""Sponsor offers and coupons: picking an offer, giving out codes, the wallet, sponsor stats.

Public functions:
    seed_offers()                       load the demo offers once (call at app startup)
    list_offers(category=None)          public catalogue, no codes (the "choose a reward" list)
    check_offer_choice(offer_id)        pact creation: is this offer usable as the pact's reward?
    issue_rewards(PactOutcome)          pact_services.settlement: coupons for first place
    wallet(user_id)                     a member's coupons; surprise ones stay hidden until opened
    reveal(coupon_id, user_id)          open a surprise reward
    redeem(coupon_id, user_id)          member pressed "Use coupon"
    sponsor_stats(sponsor)              totals only, small counts hidden

Privacy: sponsors never see who got a coupon, and nothing here touches health data.
A coupon records only why it was given ("first place"), never any numbers.
"""
import json
import secrets
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from coupon_catalog.reward_rules import REASON, PactOutcome, eligible
from coupon_catalog.store import IssuedCoupon, Offer, get_engine, now

SEED_FILE = Path(__file__).resolve().parent / "seed_offers.json"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
MIN_REPORTED_COUNT = 5  # sponsor stats show "<5" below this, so nobody can be singled out


class CouponError(Exception):
    pass


def _code(prefix: str) -> str:
    part = lambda: "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))  # noqa: E731
    return f"{prefix}-{part()}-{part()}"


def seed_offers(path: Path = SEED_FILE) -> int:
    """Load demo offers (idempotent: skips sponsor+title pairs that already exist)."""
    added = 0
    with Session(get_engine()) as s:
        existing = {(o.sponsor, o.title) for o in s.exec(select(Offer)).all()}
        for item in json.loads(path.read_text())["offers"]:
            if (item["sponsor"], item["title"]) in existing:
                continue
            s.add(Offer(**item))
            added += 1
        s.commit()
    return added


def _usable(offer: Optional[Offer], today: Optional[date] = None) -> bool:
    today = today or date.today()
    return (offer is not None and offer.active and (offer.quantity_left is None or offer.quantity_left > 0)
            and (offer.expires_on is None or offer.expires_on >= today))


def public_offer(offer: Offer) -> Dict:
    return {
        "id": offer.id, "sponsor": offer.sponsor, "title": offer.title, "description": offer.description,
        "category": offer.category, "discount_text": offer.discount_text, "is_demo": offer.is_demo,
        "expires_on": offer.expires_on.isoformat() if offer.expires_on else None,
    }


def list_offers(category: Optional[str] = None) -> List[Dict]:
    with Session(get_engine()) as s:
        offers = [o for o in s.exec(select(Offer)).all() if _usable(o)]
    if category:
        offers = [o for o in offers if o.category in (category, "any")]
    return [public_offer(o) for o in offers]


def check_offer_choice(offer_id: int) -> Dict:
    """For pact creation when the creator picks a reward: raises CouponError if the offer
    can't be used (unknown, inactive, expired or sold out)."""
    with Session(get_engine()) as s:
        offer = s.get(Offer, offer_id)
        if not _usable(offer):
            raise CouponError("That reward isn't available any more. Pick another or keep it a surprise.")
        return public_offer(offer)


def pick_surprise(session: Session, category: str) -> Optional[Offer]:
    """A surprise offer that fits the pact's goal: exact category before "any", then the
    least-given-out offer so rewards are spread across sponsors."""
    fits = [o for o in session.exec(select(Offer)).all() if _usable(o) and o.category in (category, "any")]
    if not fits:
        return None
    counts = dict(session.exec(
        select(IssuedCoupon.offer_id, func.count(IssuedCoupon.id)).group_by(IssuedCoupon.offer_id)
    ).all())
    fits.sort(key=lambda o: (o.category != category, counts.get(o.id, 0), o.id))
    return fits[0]


def _existing(session: Session, user_id: str, pact_id: str) -> Optional[IssuedCoupon]:
    return session.exec(
        select(IssuedCoupon).where(IssuedCoupon.user_id == user_id, IssuedCoupon.pact_id == pact_id)
    ).first()


def _issue_one(s: Session, outcome: PactOutcome, user_id: str) -> Optional[Dict]:
    already = _existing(s, user_id, outcome.pact_id)
    if already is not None:
        return _wallet_entry(already, s.get(Offer, already.offer_id))
    chosen = s.get(Offer, outcome.offer_id) if outcome.reward_choice == "chosen" and outcome.offer_id else None
    # a chosen offer that sold out or expired since the pact began falls back to a surprise
    offer = chosen if _usable(chosen) else pick_surprise(s, outcome.category)
    if offer is None:
        return None
    known_in_advance = offer is chosen
    coupon = IssuedCoupon(
        offer_id=offer.id, user_id=user_id, pact_id=outcome.pact_id,
        reward_type="chosen" if known_in_advance else "surprise", reason=REASON,
        code=_code(offer.code_prefix), revealed_at=now() if known_in_advance else None,
    )
    if offer.quantity_left is not None:
        offer.quantity_left -= 1
        s.add(offer)
    s.add(coupon)
    try:
        s.commit()
    except IntegrityError:  # another request issued it first
        s.rollback()
        already = _existing(s, user_id, outcome.pact_id)
        return _wallet_entry(already, s.get(Offer, already.offer_id)) if already else None
    s.refresh(coupon)
    return _wallet_entry(coupon, offer)


def issue_rewards(outcome: PactOutcome) -> List[Dict]:
    """Coupons for a finished pact's first place (ties share it). Safe to call twice: one
    coupon per member per pact. Returns the new wallet entries (one per winner who got one)."""
    issued = []
    with Session(get_engine()) as s:
        for user_id in eligible(outcome):
            entry = _issue_one(s, outcome, user_id)
            if entry is not None:
                issued.append(dict(entry, user_id=user_id))
    return issued


def _wallet_entry(coupon: IssuedCoupon, offer: Optional[Offer]) -> Dict:
    entry = {
        "id": coupon.id, "pact_id": coupon.pact_id, "reward_type": coupon.reward_type,
        "reason": coupon.reason, "issued_at": coupon.issued_at.isoformat(),
        "revealed": coupon.revealed_at is not None, "redeemed": coupon.redeemed_at is not None,
    }
    if coupon.revealed_at is None:
        entry["teaser"] = "You won a surprise reward. Open it!"
    elif offer is not None:
        entry.update(offer=public_offer(offer), code=coupon.code)
    return entry


def wallet(user_id: str) -> List[Dict]:
    with Session(get_engine()) as s:
        coupons = s.exec(
            select(IssuedCoupon).where(IssuedCoupon.user_id == user_id).order_by(IssuedCoupon.id.desc())
        ).all()
        return [_wallet_entry(c, s.get(Offer, c.offer_id)) for c in coupons]


def _own_coupon(session: Session, coupon_id: int, user_id: str) -> IssuedCoupon:
    coupon = session.get(IssuedCoupon, coupon_id)
    if coupon is None or coupon.user_id != user_id:
        raise CouponError("No such coupon.")
    return coupon


def reveal(coupon_id: int, user_id: str) -> Dict:
    with Session(get_engine()) as s:
        coupon = _own_coupon(s, coupon_id, user_id)
        if coupon.revealed_at is None:
            coupon.revealed_at = now()
            s.add(coupon)
            s.commit()
            s.refresh(coupon)
        return _wallet_entry(coupon, s.get(Offer, coupon.offer_id))


def redeem(coupon_id: int, user_id: str) -> Dict:
    with Session(get_engine()) as s:
        coupon = _own_coupon(s, coupon_id, user_id)
        if coupon.revealed_at is None:
            raise CouponError("Open the reward first.")
        if coupon.redeemed_at is None:
            coupon.redeemed_at = now()
            s.add(coupon)
            s.commit()
            s.refresh(coupon)
        return _wallet_entry(coupon, s.get(Offer, coupon.offer_id))


def _shown(count: int):
    return count if count == 0 or count >= MIN_REPORTED_COUNT else f"<{MIN_REPORTED_COUNT}"


def sponsor_stats(sponsor: str) -> Dict:
    """What a sponsor sees: per offer, how many coupons were given out and used. No user ids,
    no pact ids, no health data; counts under MIN_REPORTED_COUNT are shown as "<5"."""
    with Session(get_engine()) as s:
        offers = s.exec(select(Offer).where(Offer.sponsor == sponsor)).all()
        rows = []
        for o in offers:
            issued = s.exec(select(func.count(IssuedCoupon.id)).where(IssuedCoupon.offer_id == o.id)).one()
            redeemed = s.exec(select(func.count(IssuedCoupon.id)).where(
                IssuedCoupon.offer_id == o.id, IssuedCoupon.redeemed_at.is_not(None))).one()
            rows.append({"offer": o.title, "issued": _shown(issued), "redeemed": _shown(redeemed)})
    return {"sponsor": sponsor, "offers": rows}
