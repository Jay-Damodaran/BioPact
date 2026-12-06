"""Every route into a pact ends here: join, leave, targets, removal.

Checks consent (login_consent) before anyone joins. Baselines are not copied here:
scoring_engine keeps them by date (Baseline.as_of), so the pact's start date is the snapshot.
"""
from datetime import timedelta
from typing import Optional

from sqlmodel import Session

from DB.pacts_DB.models import MemberStatus, PactMember, PactMode, PactStatus, RankingMode
from login_consent import service as consent
from login_consent.db import local_today, session_scope
from pact_services import integrations, store
from pact_services.errors import PactError


def shows_numbers(pact) -> bool:
    """Head-to-head pacts: members see each other's real totals (e.g. miles)."""
    return pact.ranking_mode == RankingMode.RAW and pact.mode != PactMode.SOLO


def join(session: Session, pact_id: int, user_id: int,
         target_value: Optional[float] = None, share_numbers: bool = False) -> PactMember:
    """share_numbers: the person agreed that members of this pact see their real totals.
    Required for head-to-head pacts; joining one is that agreement, for that pact only."""
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise PactError("That pact doesn't exist.", 404)
    if not consent.has_consented(session, user_id):
        raise PactError("Please accept the data-sharing terms before joining a pact.", 403)
    if shows_numbers(pact) and not share_numbers:
        raise PactError("Everyone in this pact sees each other's totals. "
                        "Agree to share yours to join.", 403)

    existing = store.get_member(session, pact_id, user_id)
    if existing and existing.status == MemberStatus.ACTIVE:
        return existing  # joining twice is harmless
    if existing and existing.status == MemberStatus.REMOVED:
        raise PactError("You can't rejoin this pact.", 403)
    if pact.status != PactStatus.OPEN:
        raise PactError("This pact has already started. Join the next one!", 409)
    # The normal before the pact starts, or as of yesterday for a pact that starts later.
    as_of = min(pact.start_date, local_today()) - timedelta(days=1)
    problems = integrations.eligibility_problems(session, pact.goal_rule_id, user_id, as_of=as_of)
    if problems:
        raise PactError(" ".join(problems))
    if store.count_active_members(session, pact_id) >= pact.max_members:
        raise PactError("This pact is full.", 409)

    if existing:  # had left before the start; welcome back
        store.set_member_target(session, existing, target_value)
        return store.set_member_status(session, existing, MemberStatus.ACTIVE)
    return store.add_member(session, PactMember(pact_id=pact_id, user_id=user_id,
                                                target_value=target_value))


def leave(session: Session, pact_id: int, user_id: int) -> None:
    """Leave at any time, with no penalty. Settlement ignores members who left."""
    member = store.get_member(session, pact_id, user_id)
    if member is None or member.status != MemberStatus.ACTIVE:
        raise PactError("You're not in this pact.", 404)
    store.set_member_status(session, member, MemberStatus.LEFT)


def remove(session: Session, pact_id: int, user_id: int) -> None:
    """For fair_play: take a member out of a pact. They can't rejoin it."""
    member = store.get_member(session, pact_id, user_id)
    if member is not None:
        store.set_member_status(session, member, MemberStatus.REMOVED)


def set_target(session: Session, pact_id: int, user_id: int, target_value: Optional[float]) -> PactMember:
    member = store.get_member(session, pact_id, user_id)
    if member is None or member.status != MemberStatus.ACTIVE:
        raise PactError("You're not in this pact.", 404)
    return store.set_member_target(session, member, target_value)


def is_active_member(session: Session, pact_id: int, user_id: int) -> bool:
    member = store.get_member(session, pact_id, user_id)
    return member is not None and member.status == MemberStatus.ACTIVE


def is_member(pact_id, user_id) -> bool:
    """For other modules (messaging, Bilal's user_defined_rewards): IDs may be str or int."""
    try:
        pid, uid = int(pact_id), int(user_id)
    except (TypeError, ValueError):
        return False
    with session_scope() as session:
        return is_active_member(session, pid, uid)


def member_ids(session: Session, pact_id: int) -> list[int]:
    return [m.user_id for m in store.active_members(session, pact_id)]
