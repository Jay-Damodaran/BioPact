"""FastAPI endpoints only, with no logic. They call the modules above.

Each endpoint opens its own session and commits before replying, so the next request
always sees the change. Leaderboards show places and points only, except in head-to-head
pacts, where every member agreed on joining to show their real totals (never for private
metrics such as heart rate or HRV).
"""
from contextlib import contextmanager
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

import configs
from DB.pacts_DB.models import Pact, PactMode, PactStatus, RankingMode
from login_consent import service as users
from login_consent.db import local_today, session_scope
from login_consent.routes import current_user
from pact_services import (
    creation, integrations, invites, lifecycle, matchmaking, membership, settlement, store,
)
from pact_services.errors import PactError

router = APIRouter(tags=["pacts"])


@contextmanager
def _db():
    """A committed session, with PactError turned into a friendly HTTP error."""
    try:
        with session_scope() as session:
            yield session
    except PactError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e


def _require_demo() -> None:
    if not configs.DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not available.")


def _pact_view(session: Session, pact: Pact, me: int) -> dict:
    rule = integrations.get_rule_info(session, pact.goal_rule_id)
    member_list = store.active_members(session, pact.id)
    names = users.display_names(session, [m.user_id for m in member_list])
    place = settlement.places(session, pact.id)
    points = {s.user_id: s.total for s in integrations.latest_standings(session, pact.id)}
    numbers = membership.shows_numbers(pact) and rule is not None and not rule.private
    totals = integrations.raw_totals(session, pact.id, rule.lower_is_better) if numbers else {}
    ended = pact.status == PactStatus.ENDED
    hidden = pact.reward_is_surprise and not ended
    winners = {g.user_id for g in store.grants_for_pact(session, pact.id)} if ended else set()

    members = sorted(
        ({"user_id": m.user_id, "display_name": names.get(m.user_id, "Member"),
          "is_me": m.user_id == me, "place": place.get(m.user_id),
          "points": round(points[m.user_id], 1) if m.user_id in points else None,
          "total": round(totals[m.user_id], 1) if m.user_id in totals else None,
          "won": m.user_id in winners}
         for m in member_list),
        key=lambda r: (r["place"] is None, r["place"] or 0, r["display_name"]))
    return {
        "id": pact.id,
        "goal_rule_id": pact.goal_rule_id,
        "title": rule.title if rule else "Pact",
        "summary": rule.summary if rule else "",
        "category": rule.category if rule else None,
        "mode": pact.mode.value,
        "status": pact.status.value,
        "ranking_mode": pact.ranking_mode.value if pact.ranking_mode else None,
        "shows_numbers": membership.shows_numbers(pact),  # joining means sharing your totals
        "unit": rule.unit_label if (numbers and rule) else None,
        "total_is_average": bool(numbers and rule.lower_is_better),
        "start_date": pact.start_date.isoformat(),
        "end_date": pact.end_date.isoformat(),
        "max_members": pact.max_members,
        "member_count": len(member_list),
        "is_creator": pact.creator_id == me,
        "can_invite": (pact.mode == PactMode.FRIENDS and pact.status == PactStatus.OPEN
                       and len(member_list) < pact.max_members),
        "reward": {
            "kind": "chosen" if pact.reward_coupon_id else "surprise",
            "coupon_id": None if hidden else pact.reward_coupon_id,
            "offer": None if hidden else integrations.offer_details(session, pact.reward_coupon_id),
            "friend_reward_id": pact.reward_friend_id,
            "hidden": hidden,
        },
        "members": members,
        "i_won": me in winners,
        "winner_names": [names.get(w, "Member") for w in sorted(winners)],
    }


def _member_pact(session: Session, pact_id: int, me: int) -> Pact:
    pact = store.get_pact(session, pact_id)
    if pact is None or not membership.is_active_member(session, pact_id, me):
        raise PactError("That pact doesn't exist or you're not in it.", 404)
    return pact


# --- Pacts -----------------------------------------------------------------------

class CreatePactBody(BaseModel):
    goal_rule_id: int
    mode: PactMode  # "solo" or "friends"; matched pacts come from matchmaking
    ranking_mode: Optional[RankingMode] = None
    start_date: Optional[date] = None
    period_days: Optional[int] = None
    max_members: Optional[int] = None
    reward_coupon_id: Optional[int] = None
    reward_is_surprise: bool = False
    target_value: Optional[float] = None
    share_numbers: bool = False  # head-to-head pacts: members see each other's totals


class AcceptBody(BaseModel):
    share_numbers: bool = False


class TargetBody(BaseModel):
    target_value: Optional[float] = None


@router.get("/pacts/mine")
def my_pacts(me: int = Depends(current_user)):
    with _db() as session:
        return [_pact_view(session, p, me) for p in store.pacts_for_user(session, me)]


@router.post("/pacts")
def create_pact(body: CreatePactBody, me: int = Depends(current_user)):
    if body.mode == PactMode.MATCHED:
        raise HTTPException(status_code=422, detail="Use 'Find a match' for matched pacts.")
    today = local_today()
    with _db() as session:
        pact = creation.create_pact(
            session, creator_id=me, goal_rule_id=body.goal_rule_id, mode=body.mode, today=today,
            ranking_mode=body.ranking_mode, start_date=body.start_date,
            period_days=body.period_days, max_members=body.max_members,
            reward_coupon_id=body.reward_coupon_id, reward_is_surprise=body.reward_is_surprise)
        membership.join(session, pact.id, me, body.target_value, share_numbers=body.share_numbers)
        lifecycle.start_if_due(session, pact, today)
        return _pact_view(session, pact, me)


@router.get("/pacts/{pact_id}")
def get_pact(pact_id: int, me: int = Depends(current_user)):
    with _db() as session:
        return _pact_view(session, _member_pact(session, pact_id, me), me)


@router.post("/pacts/{pact_id}/leave")
def leave_pact(pact_id: int, me: int = Depends(current_user)):
    with _db() as session:
        membership.leave(session, pact_id, me)
        return {"ok": True}


@router.put("/pacts/{pact_id}/target")
def set_target(pact_id: int, body: TargetBody, me: int = Depends(current_user)):
    with _db() as session:
        membership.set_target(session, pact_id, me, body.target_value)
        return {"ok": True}


# --- Invites ---------------------------------------------------------------------

@router.post("/pacts/{pact_id}/invites")
def create_invite(pact_id: int, me: int = Depends(current_user)):
    with _db() as session:
        invite = invites.create(session, pact_id, me)
        return {"code": invite.code, "expires_at": invite.expires_at.isoformat()}


@router.get("/invites/{code}")
def preview_invite(code: str, me: int = Depends(current_user)):
    with _db() as session:
        pact = invites.preview(session, code, me)
        view = _pact_view(session, pact, me)
        # Before joining, show the goal and who's in, but not the leaderboard.
        return {k: view[k] for k in ("id", "title", "summary", "mode", "start_date", "end_date",
                                     "member_count", "max_members", "reward", "ranking_mode",
                                     "shows_numbers")} | {
            "member_names": [m["display_name"] for m in view["members"]]}


@router.post("/invites/{code}/accept")
def accept_invite(code: str, body: Optional[AcceptBody] = None, me: int = Depends(current_user)):
    with _db() as session:
        pact = invites.accept(session, code, me, share_numbers=bool(body and body.share_numbers))
        return _pact_view(session, pact, me)


# --- Rewards won ------------------------------------------------------------------

@router.get("/rewards/mine")
def my_rewards(me: int = Depends(current_user)):
    """Rewards this person won, newest first. Coupon codes come from Bilal's wallet."""
    with _db() as session:
        out = []
        for g in store.grants_for_user(session, me):
            pact = store.get_pact(session, g.pact_id)
            rule = integrations.get_rule_info(session, pact.goal_rule_id) if pact else None
            out.append({"pact_id": g.pact_id, "pact_title": rule.title if rule else "Pact",
                        "mode": pact.mode.value if pact else None,
                        "won_on": pact.end_date.isoformat() if pact else None,
                        "offer": integrations.offer_details(session, g.coupon_id)})
        return out


# --- Matchmaking -----------------------------------------------------------------

class QueueBody(BaseModel):
    goal_rule_id: int


@router.get("/match/queue")
def my_queue(me: int = Depends(current_user)):
    with _db() as session:
        entries = store.waiting_entries_for_user(session, me)
        out = []
        for e in entries:
            rule = integrations.get_rule_info(session, e.goal_rule_id)
            waiting = len(store.waiting_entries(session, e.goal_rule_id))
            out.append({"goal_rule_id": e.goal_rule_id, "title": rule.title if rule else "Goal",
                        "waiting_count": waiting, "needed": matchmaking.MIN_GROUP})
        return out


@router.post("/match/queue")
def join_queue(body: QueueBody, me: int = Depends(current_user)):
    with _db() as session:
        matchmaking.enqueue(session, me, body.goal_rule_id)
        return {"ok": True}


@router.delete("/match/queue/{goal_rule_id}")
def leave_queue(goal_rule_id: int, me: int = Depends(current_user)):
    with _db() as session:
        matchmaking.leave_queue(session, me, goal_rule_id)
        return {"ok": True}


# --- Demo controls (only when DEMO_MODE=true) -------------------------------------

@router.post("/demo/match/run")
def demo_run_matchmaking(me: int = Depends(current_user)):
    _require_demo()
    today = local_today()
    with _db() as session:
        new = matchmaking.run(session, today)
        lifecycle.advance(session, today)
        return {"new_pacts": new}


@router.post("/demo/advance")
def demo_advance(me: int = Depends(current_user)):
    _require_demo()
    with _db() as session:
        return lifecycle.advance(session, local_today())


@router.post("/demo/pacts/{pact_id}/end")
def demo_end_pact(pact_id: int, me: int = Depends(current_user)):
    _require_demo()
    with _db() as session:
        _member_pact(session, pact_id, me)
        result = lifecycle.end_now(session, pact_id)
        return {"winners": result["winners"], "team_won": result["team_won"]}
