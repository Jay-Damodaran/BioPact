"""Cheers between pact members: who may send what to whom. Never stored.

- Sender and recipient must both be active members of the pact (asks pact_services).
- Preset cheers, or a short message of your own.
- A cheer never contains health data: the app sends only words, and this module adds
  only the sender's display name and the pact ID.
"""
import time
from collections import defaultdict, deque

from sqlmodel import Session

from login_consent import service as users
from messaging import hub
from pact_services import membership

MAX_TEXT = 100
RATE_LIMIT = 20  # cheers per sender
RATE_WINDOW_S = 600

PRESETS = {
    "you_got_this": "You've got this! 💪",
    "proud": "So proud of you for showing up.",
    "comeback": "Tomorrow's a fresh start. Bounce back!",
    "rest": "Rest days count too. Recover well.",
    "streak": "Keep that streak going! 🔥",
    "together": "We're in this together.",
}

_recent: dict[int, deque] = defaultdict(deque)


class CheerError(ValueError):
    """Safe to show the user."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def _clean_text(text: str) -> str:
    text = " ".join((text or "").split())
    if not text:
        raise CheerError("Write a cheer or pick one.")
    if len(text) > MAX_TEXT:
        raise CheerError(f"Cheers can be at most {MAX_TEXT} characters.")
    return text


def _check_rate(sender_id: int, now: float) -> None:
    sent = _recent[sender_id]
    while sent and now - sent[0] > RATE_WINDOW_S:
        sent.popleft()
    if len(sent) >= RATE_LIMIT:
        raise CheerError("That's a lot of cheering! Try again in a few minutes.", 429)
    sent.append(now)


def send_cheer(session: Session, sender_id: int, pact_id: int, to_user_id: int,
               preset: str | None = None, text: str | None = None) -> bool:
    """Returns True if delivered right away, False if it waits for the recipient to connect."""
    if to_user_id == sender_id:
        raise CheerError("Cheer on someone else!")
    if not membership.is_active_member(session, pact_id, sender_id):
        raise CheerError("You're not in this pact.", 403)
    if not membership.is_active_member(session, pact_id, to_user_id):
        raise CheerError("They're not in this pact.", 404)
    if preset:
        if preset not in PRESETS:
            raise CheerError("Unknown cheer.")
        message = PRESETS[preset]
    else:
        message = _clean_text(text or "")
    _check_rate(sender_id, time.monotonic())

    names = users.display_names(session, [sender_id])
    return hub.deliver(to_user_id, {
        "from_user_id": sender_id,
        "from_name": names.get(sender_id, "A pact member"),
        "pact_id": pact_id,
        "text": message,
    })


def reset_rate_limits() -> None:
    """Tests only."""
    _recent.clear()
