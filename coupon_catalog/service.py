"""Sponsor offers and coupons: picking an offer, giving out codes, the wallet, sponsor stats.

Public functions:
    seed_offers()                       load the demo offers once (call at app startup)
    list_offers(category=None)          public catalogue, no codes (the "choose a reward" list)
    check_offer_choice(coupon_id)       pact creation: is this offer usable as Pact.reward_coupon_id?
    issue_rewards(PactOutcome, session) pact_services.settlement: coupons for rank 1 (PactStanding)
    wallet(user_id)                     a member's coupons; surprise ones stay hidden until opened
    reveal(coupon_id, user_id)          open a surprise reward
    redeem(coupon_id, user_id)          member pressed "Use coupon"
    sponsor_stats(sponsor)              totals only, small counts hidden

Privacy: sponsors never see who got a coupon, and nothing here touches health data.
A coupon records only why it was given ("first place"), never any numbers.
"""
import json
import re
import secrets
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from coupon_catalog.reward_rules import REASON, PactOutcome, eligible
from coupon_catalog.store import Coupon, IssuedCoupon, OfferTerms, get_engine, now
from DB.pacts_DB.models import Pact

SEED_FILE = Path(__file__).resolve().parent / "seed_offers.json"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
MIN_REPORTED_COUNT = 5  # sponsor stats show "<5" below this, so nobody can be singled out

Offer = Tuple[Coupon, Optional[OfferTerms]]  # an offer and its terms (None = no limits, no prefix set)


class CouponError(Exception):
    pass


def _code(offer: Offer) -> str:
    coupon, terms = offer
    prefix = terms.code_prefix if terms else (re.sub(r"[^A-Z]", "", coupon.sponsor.upper())[:5] or "BP")
    part = lambda: "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))  # noqa: E731
    return f"{prefix}-{part()}-{part()}"


def _category(coupon: Coupon) -> str:
    return (coupon.goal_tags or "any").split(",")[0].strip() or "any"


def _fits(coupon: Coupon, category: str) -> bool:
    tags = {t.strip() for t in (coupon.goal_tags or "any").split(",")}
    return category in tags or "any" in tags


def _offer(session: Session, coupon_id: Optional[int]) -> Optional[Offer]:
    coupon = session.get(Coupon, coupon_id) if coupon_id else None
    return (coupon, session.get(OfferTerms, coupon.id)) if coupon else None


def _all_offers(session: Session) -> List[Offer]:
    terms = {t.coupon_id: t for t in session.exec(select(OfferTerms)).all()}
    return [(c, terms.get(c.id)) for c in session.exec(select(Coupon).order_by(Coupon.id)).all()]


def seed_offers(path: Path = SEED_FILE) -> int:
    """Load demo offers (idempotent: skips sponsor+title pairs that already exist)."""
    added = 0
    with Session(get_engine()) as s:
        existing = {(c.sponsor, c.title) for c in s.exec(select(Coupon)).all()}
        for item in json.loads(path.read_text())["offers"]:
            if (item["sponsor"], item["title"]) in existing:
                continue
            coupon = Coupon(sponsor=item["sponsor"], title=item["title"], description=item["description"],
                            goal_tags=item["category"])
            s.add(coupon)
            s.flush()
            s.add(OfferTerms(coupon_id=coupon.id, discount_text=item["discount_text"],
                             code_prefix=item["code_prefix"], quantity_left=item.get("quantity_left"),
                             is_demo=item.get("is_demo", True)))
            added += 1
        s.commit()
    return added


def _usable(offer: Optional[Offer], today: Optional[date] = None) -> bool:
    if offer is None:
        return False
    coupon, terms = offer
    today = today or date.today()
    return coupon.active and (terms is None or (
        (terms.quantity_left is None or terms.quantity_left > 0)
        and (terms.expires_on is None or terms.expires_on >= today)))


def public_offer(offer: Offer) -> Dict:
    coupon, terms = offer
    return {
        "id": coupon.id, "sponsor": coupon.sponsor, "title": coupon.title, "description": coupon.description,
        "category": _category(coupon), "discount_text": terms.discount_text if terms else "",
        "is_demo": terms.is_demo if terms else True,
        "expires_on": terms.expires_on.isoformat() if terms and terms.expires_on else None,
    }


def list_offers(category: Optional[str] = None) -> List[Dict]:
    with Session(get_engine()) as s:
        offers = [o for o in _all_offers(s) if _usable(o)]
    if category:
        offers = [o for o in offers if _fits(o[0], category)]
    return [public_offer(o) for o in offers]


def check_offer_choice(coupon_id: int) -> Dict:
    """For pact creation when the creator picks a reward (Pact.reward_coupon_id): raises
    CouponError if the offer can't be used (unknown, inactive, expired or sold out)."""
    with Session(get_engine()) as s:
        offer = _offer(s, coupon_id)
        if not _usable(offer):
            raise CouponError("That reward isn't available any more. Pick another or keep it a surprise.")
        return public_offer(offer)


def pick_surprise(session: Session, category: str) -> Optional[Offer]:
    """A surprise offer that fits the pact's goal: exact category before "any", then the
    least-given-out offer so rewards are spread across sponsors."""
    fits = [o for o in _all_offers(session) if _usable(o) and _fits(o[0], category)]
    if not fits:
        return None
    counts = dict(session.exec(
        select(IssuedCoupon.coupon_id, func.count(IssuedCoupon.id)).group_by(IssuedCoupon.coupon_id)
    ).all())
    fits.sort(key=lambda o: (_category(o[0]) != category, counts.get(o[0].id, 0), o[0].id))
    return fits[0]


def _existing(session: Session, user_id: int, pact_id: int) -> Optional[IssuedCoupon]:
    return session.exec(
        select(IssuedCoupon).where(IssuedCoupon.user_id == user_id, IssuedCoupon.pact_id == pact_id)
    ).first()


def _issue_one(s: Session, outcome: PactOutcome, user_id: int, own_session: bool) -> Optional[Dict]:
    already = _existing(s, user_id, outcome.pact_id)
    if already is not None:
        return _wallet_entry(already, _offer(s, already.coupon_id))
    chosen = _offer(s, outcome.reward_coupon_id)
    # a chosen offer that sold out or expired since the pact began falls back to a surprise
    offer = chosen if _usable(chosen) else pick_surprise(s, outcome.category)
    if offer is None:
        return None
    is_chosen = chosen is not None and offer[0].id == chosen[0].id
    hidden = not is_chosen or outcome.reward_is_surprise
    coupon = IssuedCoupon(
        coupon_id=offer[0].id, user_id=user_id, pact_id=outcome.pact_id,
        reward_type="chosen" if is_chosen else "surprise", reason=REASON,
        code=_code(offer), revealed_at=None if hidden else now(),
    )
    terms = offer[1]
    if terms is not None and terms.quantity_left is not None:
        terms.quantity_left -= 1
        s.add(terms)
    s.add(coupon)
    if not own_session:  # inside the caller's transaction: it commits
        s.flush()
        return _wallet_entry(coupon, offer)
    try:
        s.commit()
    except IntegrityError:  # another request issued it first
        s.rollback()
        already = _existing(s, user_id, outcome.pact_id)
        return _wallet_entry(already, _offer(s, already.coupon_id)) if already else None
    s.refresh(coupon)
    return _wallet_entry(coupon, _offer(s, coupon.coupon_id))


def _friend_reward_pact(s: Session, pact_id: int) -> bool:
    """True when the creator picked a friend reward instead of a coupon (no coupon then)."""
    pact = s.get(Pact, pact_id)
    return pact is not None and pact.reward_friend_id is not None and pact.reward_coupon_id is None


def issue_rewards(outcome: PactOutcome, session: Optional[Session] = None) -> List[Dict]:
    """Coupons for a finished pact's first place (ties share it). Safe to call twice: one
    coupon per member per pact. Returns the new wallet entries (one per winner who got one).

    pact_services.settlement should pass its own session: it is writing RewardGrant rows in
    an open transaction, and SQLite allows one writer at a time, so a second connection would
    wait and fail with "database is locked". With a session, nothing is committed here.
    A pact whose reward is a friend reward gets no coupon."""
    if session is not None:
        return _issue_all(session, outcome, own_session=False)
    with Session(get_engine()) as s:
        return _issue_all(s, outcome, own_session=True)


def _issue_all(s: Session, outcome: PactOutcome, own_session: bool) -> List[Dict]:
    if _friend_reward_pact(s, outcome.pact_id):
        return []
    issued = []
    for user_id in eligible(outcome):
        entry = _issue_one(s, outcome, user_id, own_session)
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


def wallet(user_id: int) -> List[Dict]:
    user_id = int(user_id)  # main.py may pass our User.id as text
    with Session(get_engine()) as s:
        coupons = s.exec(
            select(IssuedCoupon).where(IssuedCoupon.user_id == user_id).order_by(IssuedCoupon.id.desc())
        ).all()
        return [_wallet_entry(c, _offer(s, c.coupon_id)) for c in coupons]


def _own_coupon(session: Session, coupon_id: int, user_id: int) -> IssuedCoupon:
    coupon = session.get(IssuedCoupon, coupon_id)
    if coupon is None or coupon.user_id != user_id:
        raise CouponError("No such coupon.")
    return coupon


def reveal(coupon_id: int, user_id: int) -> Dict:
    user_id = int(user_id)  # main.py may pass our User.id as text
    with Session(get_engine()) as s:
        coupon = _own_coupon(s, coupon_id, user_id)
        if coupon.revealed_at is None:
            coupon.revealed_at = now()
            s.add(coupon)
            s.commit()
            s.refresh(coupon)
        return _wallet_entry(coupon, _offer(s, coupon.coupon_id))


def redeem(coupon_id: int, user_id: int) -> Dict:
    user_id = int(user_id)  # main.py may pass our User.id as text
    with Session(get_engine()) as s:
        coupon = _own_coupon(s, coupon_id, user_id)
        if coupon.revealed_at is None:
            raise CouponError("Open the reward first.")
        if coupon.redeemed_at is None:
            coupon.redeemed_at = now()
            s.add(coupon)
            s.commit()
            s.refresh(coupon)
        return _wallet_entry(coupon, _offer(s, coupon.coupon_id))


def _shown(count: int):
    return count if count == 0 or count >= MIN_REPORTED_COUNT else f"<{MIN_REPORTED_COUNT}"


def sponsor_stats(sponsor: str) -> Dict:
    """What a sponsor sees: per offer, how many coupons were given out and used. No user ids,
    no pact ids, no health data; counts under MIN_REPORTED_COUNT are shown as "<5"."""
    with Session(get_engine()) as s:
        offers = s.exec(select(Coupon).where(Coupon.sponsor == sponsor)).all()
        rows = []
        for o in offers:
            issued = s.exec(select(func.count(IssuedCoupon.id)).where(IssuedCoupon.coupon_id == o.id)).one()
            redeemed = s.exec(select(func.count(IssuedCoupon.id)).where(
                IssuedCoupon.coupon_id == o.id, IssuedCoupon.redeemed_at.is_not(None))).one()
            rows.append({"offer": o.title, "issued": _shown(issued), "redeemed": _shown(redeemed)})
    return {"sponsor": sponsor, "offers": rows}
