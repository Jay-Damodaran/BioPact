"""Users and consent. The only code that writes the User and Consent tables.

Also the only code that writes Credential (email + password hash).

Login decision for the hackathon: our own accounts (no "Sign in with SensorBio" yet).
- People sign up with a display name, email and password, and log in with email and password.
  A new account has no SensorBio data until data_sync links it.
- Demo (DEMO_MODE only): the demo people data_sync.seed created get demo accounts,
  <name>@demo.biopact with DEMO_PASSWORD. Real participants get no account this way.
"""
import re
import time
from typing import Optional

from sqlmodel import Session, select

from DB.users_DB.models import Consent, User
from login_consent.models import Credential
from login_consent.passwords import DUMMY_HASH, hash_password, verify_password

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
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_EMAIL_LENGTH = 254
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Too many wrong passwords for one email: wait before trying again.
MAX_FAILURES = 5
FAILURE_WINDOW_S = 15 * 60
_failures: dict[str, list[float]] = {}

DEMO_PREFIX = "demo:"  # data_sync.seed's sensorbio_user_id for demo people
DEMO_EMAIL_DOMAIN = "demo.biopact"
DEMO_PASSWORD = "biopact-demo"  # demo people only; their data is simulated


class LoginError(ValueError):
    """A problem the user can fix; the message is safe to show them."""


def clean_display_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise LoginError("Enter a name to show your pact members.")
    if len(name) > MAX_NAME_LENGTH:
        raise LoginError(f"Names can be at most {MAX_NAME_LENGTH} characters.")
    return name


def clean_email(email: str) -> str:
    email = (email or "").strip().lower()
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_RE.match(email):
        raise LoginError("Enter a valid email address.")
    return email


def check_password(password: str) -> str:
    password = password or ""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise LoginError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise LoginError(f"Passwords can be at most {MAX_PASSWORD_LENGTH} characters.")
    return password


def _credential_for_email(session: Session, email: str) -> Optional[Credential]:
    return session.exec(select(Credential).where(Credential.email == email)).first()


def set_login(session: Session, user_id: int, email: str, password: str) -> Credential:
    """Give an existing user an email and password (replaces any they had)."""
    email, password = clean_email(email), check_password(password)
    taken = _credential_for_email(session, email)
    if taken and taken.user_id != user_id:
        raise LoginError("An account with that email already exists. Log in instead.")
    cred = session.exec(select(Credential).where(Credential.user_id == user_id)).first()
    if cred is None:
        cred = Credential(user_id=user_id, email=email, password_hash="")
    cred.email, cred.password_hash = email, hash_password(password)
    session.add(cred)
    session.flush()
    return cred


def sign_up(session: Session, display_name: str, email: str, password: str) -> User:
    """A new account. Checks everything before writing anything."""
    name, email, password = clean_display_name(display_name), clean_email(email), check_password(password)
    if _credential_for_email(session, email):
        raise LoginError("An account with that email already exists. Log in instead.")
    user = create_user(session, name)
    set_login(session, user.id, email, password)
    return user


def _recent_failures(email: str, now: float) -> list[float]:
    recent = [t for t in _failures.get(email, []) if now - t < FAILURE_WINDOW_S]
    _failures[email] = recent
    return recent


def log_in(session: Session, email: str, password: str) -> int:
    """The user ID for this email and password. One message for every wrong combination."""
    email = (email or "").strip().lower()
    now = time.monotonic()
    if len(_recent_failures(email, now)) >= MAX_FAILURES:
        raise LoginError("Too many tries. Wait a few minutes and try again.")
    cred = _credential_for_email(session, email) if email else None
    ok = verify_password(password or "", cred.password_hash if cred else DUMMY_HASH)
    if not (cred and ok):
        _failures[email].append(now)
        raise LoginError("That email and password don't match.")
    _failures.pop(email, None)
    return cred.user_id


def clear_failures() -> None:
    """Tests only."""
    _failures.clear()


def ensure_demo_accounts(session: Session) -> list[str]:
    """Demo mode: give each demo person (and only them) a demo account. Returns their emails."""
    emails = []
    demo_people = session.exec(select(User).where(User.sensorbio_user_id.startswith(DEMO_PREFIX)))
    for user in demo_people:
        email = f"{user.sensorbio_user_id[len(DEMO_PREFIX):]}@{DEMO_EMAIL_DOMAIN}"
        cred = session.exec(select(Credential).where(Credential.user_id == user.id)).first()
        if cred is None:
            set_login(session, user.id, email, DEMO_PASSWORD)
        emails.append(cred.email if cred else email)
    return sorted(emails)


def create_user(session: Session, display_name: str) -> User:
    user = User(display_name=clean_display_name(display_name))
    session.add(user)
    session.flush()
    return user


def get_user(session: Session, user_id: int) -> Optional[User]:
    return session.get(User, user_id)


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
