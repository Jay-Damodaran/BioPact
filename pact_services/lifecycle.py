"""Moves pacts between states: open -> active at the start date, active -> ended after the
end date. When a pact ends, calls settlement.

`advance` runs on a timer from main.py (and after creating or matching pacts), so it
must be safe to call any number of times.
"""
from datetime import date

from sqlmodel import Session

from DB.pacts_DB.models import Pact, PactStatus
from pact_services import settlement, store
from pact_services.errors import PactError


def start_if_due(session: Session, pact: Pact, today: date) -> bool:
    if pact.status == PactStatus.OPEN and pact.start_date <= today:
        store.set_pact_status(session, pact, PactStatus.ACTIVE)
        return True
    return False


def end_and_settle(session: Session, pact: Pact) -> dict:
    if pact.status != PactStatus.ENDED:
        store.set_pact_status(session, pact, PactStatus.ENDED)
    return settlement.settle(session, pact.id)


def advance(session: Session, today: date) -> dict:
    started = [p.id for p in store.pacts_to_start(session, today) if start_if_due(session, p, today)]
    ended = [end_and_settle(session, p)["pact_id"] for p in store.pacts_to_end(session, today)]
    return {"started": started, "ended": ended}


def end_now(session: Session, pact_id: int) -> dict:
    """Demo control ("skip to the end"): end a pact today and settle it."""
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise PactError("That pact doesn't exist.", 404)
    if pact.status == PactStatus.OPEN:
        store.set_pact_status(session, pact, PactStatus.ACTIVE)
    return end_and_settle(session, pact)
