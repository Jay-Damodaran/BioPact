"""Users and consent. The only code that writes the User and Consent tables.

Login decision for the hackathon: our own users table (no "Sign in with SensorBio" yet).
- Demo: data_sync creates a user for each person in the SensorBio org, and people pick
  themselves from that list (only when DEMO_MODE is on).
- Anyone can also sign up with just a display name. Such a user has no SensorBio data
  until data_sync links them.
"""
from typing import Optional

from sqlmodel import Session, select

from DB.users_DB.models import Consent, User

# Bump this when TERMS changes: everyone is asked to accept again before joining a pact.
TERMS_VERSION = "2026-12-05"

TERMS = [
    "BioPact reads your SensorBio wristband data (sleep, activity, recovery) to score your pacts.",
    "Pact members see your progress against your own normal, your points and your place. "
    "They never see your heart-rate variability, stress or resting heart rate.",
    "Raw numbers such as steps or hours slept are shared only if you turn that on below.",
    "Sponsors never see your health data or your name. They only see how many coupons were used.",
    "BioPact is a wellness game, not medical advice. It does not diagnose anything.",
    "You can leave any pact at any time.",
]

MAX_NAME_LENGTH = 40


class LoginError(ValueError):
    """A problem the user can fix; the message is safe to show them."""


def clean_display_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise LoginError("Enter a name to show your pact members.")
    if len(name) > MAX_NAME_LENGTH:
        raise LoginError(f"Names can be at most {MAX_NAME_LENGTH} characters.")
    return name


def create_user(session: Session, display_name: str) -> User:
    user = User(display_name=clean_display_name(display_name))
    session.add(user)
    session.flush()
    return user


def get_user(session: Session, user_id: int) -> Optional[User]:
    return session.get(User, user_id)


def list_users(session: Session) -> list[User]:
    """Everyone, for the demo "who are you?" picker. Only used when DEMO_MODE is on."""
    return list(session.exec(select(User).order_by(User.display_name)))


def display_names(session: Session, user_ids: list[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    rows = session.exec(select(User).where(User.id.in_(user_ids)))
    return {u.id: u.display_name for u in rows}


def record_consent(session: Session, user_id: int, share_progress: bool,
                   share_raw_values: bool) -> Consent:
    """Store what the user agreed to. A new row per acceptance; the latest one wins."""
    if not share_progress:
        raise LoginError("Pacts need to share your progress with members. "
                         "You can still track goals without accepting.")
    consent = Consent(user_id=user_id, terms_version=TERMS_VERSION,
                      share_progress=share_progress, share_raw_values=share_raw_values)
    session.add(consent)
    session.flush()
    return consent


def latest_consent(session: Session, user_id: int) -> Optional[Consent]:
    stmt = (select(Consent).where(Consent.user_id == user_id)
            .order_by(Consent.accepted_at.desc(), Consent.id.desc()))
    return session.exec(stmt).first()


def has_consented(session: Session, user_id: int) -> bool:
    """True when the user accepted the current terms and shares progress. Checked before joining a pact."""
    consent = latest_consent(session, user_id)
    return bool(consent and consent.terms_version == TERMS_VERSION and consent.share_progress)


def shares_raw_values(session: Session, user_id: int) -> bool:
    consent = latest_consent(session, user_id)
    return bool(consent and consent.share_raw_values)
