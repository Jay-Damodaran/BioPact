"""Login sessions, kept in memory.

A random token in an HttpOnly cookie maps to a user ID. Sessions end when the server
restarts, which is fine for the hackathon and needs no new table or dependency.
"""
import secrets

COOKIE_NAME = "biopact_session"

_sessions: dict[str, int] = {}


def start(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = user_id
    return token


def user_for(token: str | None) -> int | None:
    if not token:
        return None
    return _sessions.get(token)


def end(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def clear_all() -> None:
    """Tests only."""
    _sessions.clear()
