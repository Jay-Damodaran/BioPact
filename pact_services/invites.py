"""Creates and checks friend invite codes (expiry, pact still open, not full).
Accepting a code calls membership.join.

Each code works once (Invite.used_by holds one person), so the app makes a fresh code
per friend with one tap. Codes use letters and digits that are hard to mix up.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session

from DB.pacts_DB.models import Invite, Pact, PactMode, PactStatus
from pact_services import membership, store
from pact_services.errors import PactError

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
CODE_LENGTH = 6
VALID_FOR = timedelta(days=3)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """SQLite drops the timezone; stored times are UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def normalize_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def create(session: Session, pact_id: int, created_by: int, now: Optional[datetime] = None) -> Invite:
    now = now or _now()
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise PactError("That pact doesn't exist.", 404)
    if pact.mode != PactMode.FRIENDS:
        raise PactError("Only friend pacts take invites.")
    if not membership.is_active_member(session, pact_id, created_by):
        raise PactError("Only members can invite friends.", 403)
    if pact.status != PactStatus.OPEN:
        raise PactError("This pact has already started.", 409)
    if store.count_active_members(session, pact_id) >= pact.max_members:
        raise PactError("This pact is full.", 409)

    for _ in range(10):
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        if store.get_invite(session, code) is None:
            return store.add_invite(session, Invite(code=code, pact_id=pact_id, created_by=created_by,
                                                    expires_at=now + VALID_FOR))
    raise PactError("Couldn't make a code. Try again.", 500)


def _valid_invite(session: Session, code: str, user_id: int, now: datetime) -> tuple[Invite, Pact]:
    invite = store.get_invite(session, normalize_code(code))
    if invite is None:
        raise PactError("That code doesn't match any pact. Check it and try again.", 404)
    if invite.used_by is not None and invite.used_by != user_id:
        raise PactError("That code has already been used. Ask for a new one.", 410)
    if _aware(invite.expires_at) <= now:
        raise PactError("That code has expired. Ask for a new one.", 410)
    pact = store.get_pact(session, invite.pact_id)
    if pact is None or pact.status != PactStatus.OPEN:
        raise PactError("This pact has already started.", 409)
    return invite, pact


def preview(session: Session, code: str, user_id: int, now: Optional[datetime] = None) -> Pact:
    """The pact behind a code, so the app can show it before the friend joins."""
    _, pact = _valid_invite(session, code, user_id, now or _now())
    return pact


def accept(session: Session, code: str, user_id: int, now: Optional[datetime] = None,
           share_numbers: bool = False) -> Pact:
    invite, pact = _valid_invite(session, code, user_id, now or _now())
    membership.join(session, pact.id, user_id, share_numbers=share_numbers)
    if invite.used_by is None:
        store.mark_invite_used(session, invite, user_id)
    return pact
