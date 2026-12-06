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
from DB.users_DB.models import User
from demo.seed_pacts import DEMO_PREFIX, PLANS, _demo_ids

PSEUDONYM = "Participant "


def _real_users(session: Session) -> list[User]:
    return [u for u in session.exec(select(User).where(User.sensorbio_user_id.is_not(None)))
            if not u.sensorbio_user_id.startswith(DEMO_PREFIX)]


def _winner_who_can_log_in(session: Session) -> Optional[str]:
    """Login email of a demo person who won a finished pact (real participants have no login)."""
    for pact in session.exec(select(Pact).where(Pact.status == PactStatus.ENDED).order_by(Pact.id.desc())):
        newest = session.exec(select(func.max(PactStanding.as_of)).where(PactStanding.pact_id == pact.id)).one()
        for row in session.exec(select(PactStanding).where(PactStanding.pact_id == pact.id,
                                                           PactStanding.as_of == newest, PactStanding.rank == 1)):
            user = session.get(User, row.user_id)
            if user and (user.sensorbio_user_id or "").startswith(DEMO_PREFIX):
                return f"{user.sensorbio_user_id[len(DEMO_PREFIX):]}@demo.biopact"
    return None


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
        winner = _winner_who_can_log_in(session)
        lines.append(f"Won pact + reward: log in as {winner} (password biopact-demo)" if winner
                     else "No demo person has won a finished pact  <- run: python -m demo.seed_pacts")
        ready = configs.DEMO_MODE and len(demo) == 6 and len(pacts) >= len(PLANS) and real and winner
        lines.append("READY" if ready else "NOT READY: fix the lines marked <-")
    return lines


def main() -> None:
    engine = get_engine()
    init_db(engine)
    print("\n".join(report(engine)))


if __name__ == "__main__":
    main()
