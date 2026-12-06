"""Let a real hackathon participant log in as themselves, with their own email and password.

    python -m demo.claim_account "Jay"        # part of your name as SensorBio has it

Demo mode only (DEMO_MODE=true). Run it on the laptop that hosts the demo, confirm the name
is yours, and type your own email and password when asked
(the password isn't shown). Then rerun `python -m demo.seed_pacts`: people who claimed an
account are put first into the real-participants pact, so they can log in and see their
real result.

Why this is OK: participants agreed to share their data for the hackathon (DECISIONS.md).
Each person sets their own password; there is no shared password for real people. Consent is
recorded with raw-number sharing off. Goes through login_consent; writes no table directly.
"""
import argparse
import getpass
import sys

from sqlmodel import Session, select

import configs
from DB.engine import get_engine, init_db, session_scope
from DB.users_DB.models import User
from demo.seed_pacts import DEMO_PREFIX, use_engine_everywhere


class ClaimError(ValueError):
    pass


def find_participant(session: Session, name: str) -> User:
    """The one real participant whose name contains `name` (case ignored)."""
    needle = (name or "").strip().lower()
    if len(needle) < 2:
        raise ClaimError("Type at least two letters of your name.")
    matches = [u for u in session.exec(select(User).where(User.sensorbio_user_id.is_not(None)))
               if not u.sensorbio_user_id.startswith(DEMO_PREFIX) and needle in u.display_name.lower()]
    if not matches:
        raise ClaimError("No participant has that name. Try the name your SensorBio account uses.")
    if len(matches) > 1:
        raise ClaimError(f"{len(matches)} participants match. Type more of your name.")
    return matches[0]


def claim(session: Session, name: str, email: str, password: str) -> tuple[int, str]:
    """Give the participant a login and record their consent. Returns (user id, email).

    Demo mode only: outside a demo, real participants link their data through the app.
    """
    from login_consent import service
    if not configs.DEMO_MODE:
        raise ClaimError("Claiming is for the demo only: set DEMO_MODE=true in .env first.")
    user = find_participant(session, name)
    try:
        cred = service.set_login(session, user.id, email, password)
    except service.LoginError as e:
        raise ClaimError(str(e)) from e
    if not service.has_consented(session, user.id):
        service.record_consent(session, user.id, share_progress=True, share_raw_values=False)
    return user.id, cred.email


def main() -> None:
    parser = argparse.ArgumentParser(description="Claim your participant record with your own login.")
    parser.add_argument("name", help="part of your name, as your SensorBio account has it")
    args = parser.parse_args()
    engine = get_engine()
    init_db(engine)
    use_engine_everywhere(engine)
    try:
        with session_scope(engine) as session:
            user = find_participant(session, args.name)
            print(f"Found: {user.display_name}")
            if input("Is this you? Only claim your own record. [y/N] ").strip().lower() != "y":
                raise ClaimError("Nothing was changed.")
            email = input("Your email: ")
            password = getpass.getpass("Choose a password (8+ characters, not shown): ")
            if password != getpass.getpass("Same password again: "):
                raise ClaimError("The passwords didn't match. Nothing was changed.")
            _, email = claim(session, args.name, email, password)
    except ClaimError as e:
        sys.exit(str(e))
    print(f"Done. Log in as {email}. Now run: python -m demo.seed_pacts")


if __name__ == "__main__":
    main()
