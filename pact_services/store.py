"""All reads and writes to pacts_DB. The only code that touches pacts_DB; everything else goes through it.

Tables (Jay's models in DB/pacts_DB/models.py): Pact, PactMember, Invite,
MatchQueueEntry, RewardGrant. Functions take the caller's session and flush, so a
whole request commits or rolls back together.
"""
from datetime import date, datetime
from typing import Optional

from sqlmodel import Session, func, select

from DB.pacts_DB.models import (
    Invite, MatchQueueEntry, MemberStatus, Pact, PactMember, PactStatus, RewardGrant,
)


def _save(session: Session, row):
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


# --- Pacts -----------------------------------------------------------------------

def add_pact(session: Session, pact: Pact) -> Pact:
    return _save(session, pact)


def get_pact(session: Session, pact_id: int) -> Optional[Pact]:
    return session.get(Pact, pact_id)


def set_pact_status(session: Session, pact: Pact, status: PactStatus) -> Pact:
    pact.status = status
    return _save(session, pact)


def pacts_to_start(session: Session, today: date) -> list[Pact]:
    stmt = select(Pact).where(Pact.status == PactStatus.OPEN, Pact.start_date <= today)
    return list(session.exec(stmt))


def pacts_to_end(session: Session, today: date) -> list[Pact]:
    """Active pacts whose last day is over (end_date is the last day that counts)."""
    stmt = select(Pact).where(Pact.status == PactStatus.ACTIVE, Pact.end_date < today)
    return list(session.exec(stmt))


def pacts_for_user(session: Session, user_id: int) -> list[Pact]:
    stmt = (select(Pact).join(PactMember, PactMember.pact_id == Pact.id)
            .where(PactMember.user_id == user_id, PactMember.status == MemberStatus.ACTIVE)
            .order_by(Pact.created_at.desc()))
    return list(session.exec(stmt))


# --- Members ---------------------------------------------------------------------

def get_member(session: Session, pact_id: int, user_id: int) -> Optional[PactMember]:
    stmt = select(PactMember).where(PactMember.pact_id == pact_id, PactMember.user_id == user_id)
    return session.exec(stmt).first()


def add_member(session: Session, member: PactMember) -> PactMember:
    return _save(session, member)


def set_member_status(session: Session, member: PactMember, status: MemberStatus) -> PactMember:
    member.status = status
    return _save(session, member)


def set_member_target(session: Session, member: PactMember, target: Optional[float]) -> PactMember:
    member.target_value = target
    return _save(session, member)


def active_members(session: Session, pact_id: int) -> list[PactMember]:
    stmt = (select(PactMember)
            .where(PactMember.pact_id == pact_id, PactMember.status == MemberStatus.ACTIVE)
            .order_by(PactMember.joined_at, PactMember.id))
    return list(session.exec(stmt))


def count_active_members(session: Session, pact_id: int) -> int:
    stmt = select(func.count()).select_from(PactMember).where(
        PactMember.pact_id == pact_id, PactMember.status == MemberStatus.ACTIVE)
    return session.exec(stmt).one()


# --- Invites ---------------------------------------------------------------------

def add_invite(session: Session, invite: Invite) -> Invite:
    return _save(session, invite)


def get_invite(session: Session, code: str) -> Optional[Invite]:
    return session.exec(select(Invite).where(Invite.code == code)).first()


def mark_invite_used(session: Session, invite: Invite, user_id: int) -> Invite:
    invite.used_by = user_id
    return _save(session, invite)


def open_invites(session: Session, pact_id: int, now: datetime) -> list[Invite]:
    stmt = select(Invite).where(Invite.pact_id == pact_id, Invite.used_by.is_(None),
                                Invite.expires_at > now)
    return list(session.exec(stmt))


# --- Match queue -----------------------------------------------------------------

def add_queue_entry(session: Session, entry: MatchQueueEntry) -> MatchQueueEntry:
    return _save(session, entry)


def waiting_entry(session: Session, user_id: int, goal_rule_id: int) -> Optional[MatchQueueEntry]:
    stmt = select(MatchQueueEntry).where(MatchQueueEntry.user_id == user_id,
                                         MatchQueueEntry.goal_rule_id == goal_rule_id,
                                         MatchQueueEntry.matched_pact_id.is_(None))
    return session.exec(stmt).first()


def waiting_entries(session: Session, goal_rule_id: Optional[int] = None) -> list[MatchQueueEntry]:
    stmt = select(MatchQueueEntry).where(MatchQueueEntry.matched_pact_id.is_(None))
    if goal_rule_id is not None:
        stmt = stmt.where(MatchQueueEntry.goal_rule_id == goal_rule_id)
    return list(session.exec(stmt.order_by(MatchQueueEntry.enqueued_at, MatchQueueEntry.id)))


def waiting_entries_for_user(session: Session, user_id: int) -> list[MatchQueueEntry]:
    stmt = select(MatchQueueEntry).where(MatchQueueEntry.user_id == user_id,
                                         MatchQueueEntry.matched_pact_id.is_(None))
    return list(session.exec(stmt))


def mark_matched(session: Session, entry: MatchQueueEntry, pact_id: int) -> MatchQueueEntry:
    entry.matched_pact_id = pact_id
    return _save(session, entry)


def remove_queue_entry(session: Session, entry: MatchQueueEntry) -> None:
    session.delete(entry)
    session.flush()


# --- Reward grants ---------------------------------------------------------------

def add_reward_grant(session: Session, grant: RewardGrant) -> RewardGrant:
    return _save(session, grant)


def grants_for_user(session: Session, user_id: int) -> list[RewardGrant]:
    stmt = (select(RewardGrant).where(RewardGrant.user_id == user_id)
            .order_by(RewardGrant.granted_at.desc()))
    return list(session.exec(stmt))


def grants_for_pact(session: Session, pact_id: int) -> list[RewardGrant]:
    return list(session.exec(select(RewardGrant).where(RewardGrant.pact_id == pact_id)))
