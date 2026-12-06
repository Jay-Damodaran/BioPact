"""Is this machine ready to demo? Prints what the app will show, and who to log in as.

    python -m demo.check

Reads only. Prints counts and display names (what the app itself shows), never health values.
"""
from typing import Optional

from sqlalchemy import func
from sqlmodel import Session, select

import configs
from DB.bioprofiles_DB.models import DailyMetric
from DB.engine import get_engine, init_db, session_scope
from DB.pacts_DB.models import Pact, PactMember, PactStatus
from DB.scores_DB.models import PactStanding
from DB.users_DB.models import Credential, User
from demo.seed_pacts import DEMO_PREFIX, PLANS, _demo_ids, claimed_accounts

PSEUDONYM = "Participant "


def _real_users(session: Session) -> list[User]:
    return [u for u in session.exec(select(User).where(User.sensorbio_user_id.is_not(None)))
            if not u.sensorbio_user_id.startswith(DEMO_PREFIX)]


def _finished_pacts(session: Session):
    """(pact, winner ids, all-real?) for each finished pact, newest first."""
    demo = set(_demo_ids(session).values())
    for pact in session.exec(select(Pact).where(Pact.status == PactStatus.ENDED).order_by(Pact.id.desc())):
        newest = session.exec(select(func.max(PactStanding.as_of)).where(PactStanding.pact_id == pact.id)).one()
        winners = list(session.exec(select(PactStanding.user_id).where(
            PactStanding.pact_id == pact.id, PactStanding.as_of == newest, PactStanding.rank == 1)))
        members = set(session.exec(select(PactMember.user_id).where(PactMember.pact_id == pact.id)))
        yield pact, winners, not (members & demo)


def _logins(session: Session, user_ids) -> dict[int, str]:
    """Who can log in: claimed accounts, and demo people (the app gives them accounts at start)."""
    out = {c.user_id: c.email for c in session.exec(select(Credential).where(Credential.user_id.in_(list(user_ids))))}
    for user_id in user_ids:
        user = session.get(User, user_id)
        if user_id not in out and user and (user.sensorbio_user_id or "").startswith(DEMO_PREFIX):
            out[user_id] = f"{user.sensorbio_user_id[len(DEMO_PREFIX):]}@demo.biopact"
    return out


def _winner_lines(session: Session) -> tuple[list[str], bool]:
    """What to log in as for the 'You won!' step. True if some winner can log in."""
    lines, can = [], False
    real_done = demo_done = False
    for pact, winners, all_real in _finished_pacts(session):
        logins = _logins(session, winners)
        if all_real and not real_done:
            real_done = True
            if logins:
                lines.append(f"Real pact won by a real person: log in as {', '.join(logins.values())} (their own password)")
                can = True
            else:
                lines.append("Real pact: its winner hasn't claimed an account. If they're here: "
                             "python -m demo.claim_account \"<their name>\". Anyone who claimed can still view it.")
        elif not all_real and not demo_done and any(e.endswith("@demo.biopact") for e in logins.values()):
            demo_done = True
            lines.append(f"Demo pact won by a demo person: log in as {next(iter(logins.values()))} (password biopact-demo)")
            can = True
    claimed = len(claimed_accounts(session))
    lines.append(f"Real participants with their own login: {claimed}"
                 + ("" if claimed else "  (optional: python -m demo.claim_account \"<your name>\", then rerun demo.seed_pacts)"))
    return lines, can


def report(engine) -> list[str]:
    lines = [f"Database: {configs.DB_PATH}",
             f"Demo mode (demo login + demo buttons): {'ON' if configs.DEMO_MODE else 'OFF  <- set DEMO_MODE=true in .env'}",
             f"SensorBio key: {'set (the app will sync in the background)' if configs.SENSORBIO_ORG_API_KEY else 'not set (no syncing; fine for the demo)'}"]
    with session_scope(engine) as session:
        real = _real_users(session)
        pseudo = sum(u.display_name.startswith(PSEUDONYM) for u in real)
        names = ("shown as 'Participant N'" if real and pseudo == len(real)
                 else "shown by their REAL names" if pseudo == 0 else f"{pseudo} as 'Participant N', the rest by real name")
        last = session.exec(select(func.max(DailyMetric.day)).where(DailyMetric.source == "sensorbio")).one()
        lines.append(f"Real participants: {len(real)}, {names}; last real data: {last or 'none'}")
        demo = _demo_ids(session)
        lines.append(f"Demo people: {len(demo)} of 6" + ("" if len(demo) == 6 else "  <- run: python -m data_sync.seed"))
        pacts = session.exec(select(Pact).order_by(Pact.id)).all()
        lines.append(f"Pacts: {len(pacts)}" + ("" if len(pacts) >= len(PLANS) else "  <- run: python -m demo.seed_pacts"))
        winner_lines, winner = _winner_lines(session)
        lines += winner_lines
        if not winner:
            lines.append("Nobody who can log in has won a finished pact  <- run: python -m demo.seed_pacts")
        ready = configs.DEMO_MODE and len(demo) == 6 and len(pacts) >= len(PLANS) and real and winner
        lines.append("READY" if ready else "NOT READY: fix the lines marked <-")
    return lines


def main() -> None:
    engine = get_engine()
    init_db(engine)
    print("\n".join(report(engine)))


if __name__ == "__main__":
    main()
