"""Fair play: automatic flags, member reports, and removal from a pact.

- detect(engine, as_of): run the checks in detectors.py over recent days, store new flags.
- report(...): a member reports another member of the same pact, with a fixed reason.
- A member is removed only when BOTH hold (never on one alone):
    1. reports from at least half of the other active members (at least one), and
    2. an unresolved automatic flag on one of the pact's days.
  Removal goes through pact_services.membership.remove (ARCHITECTURE.md), never by
  writing pact tables here.
- pact_status(...): other members see only "under review"; the person themselves also
  sees which metric and day looked unusual. Never values.
"""
import logging
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session

from DB.engine import session_scope
from fair_play import detectors, store

log = logging.getLogger(__name__)

DETECT_WINDOW_DAYS = 14  # days checked on each run (late data gets re-checked)
SPIKE_HISTORY_DAYS = 28  # history before each checked day, for "normal"
REASONS = {
    "impossible_numbers": "Their numbers look impossible",
    "sharing_band": "They seem to share a band with someone",
    "someone_else_wearing": "Someone else may be wearing their band",
    "other": "Something else seems unfair",
}
REPORT_MIN_SHARE = 0.5  # share of the other members who must report


class FairPlayError(ValueError):
    """A request we refuse. The message is safe to show the user."""


@dataclass(frozen=True)
class ReportResult:
    report_id: int
    removed: bool  # the reported member was removed from the pact
    removal_pending: bool  # removal rule met, but pact_services isn't available to do it


# --- automatic flags ----------------------------------------------------------------

def detect(engine: Engine, as_of: date) -> dict[str, int]:
    """Check the last DETECT_WINDOW_DAYS days for everyone; store new flags. Counts only."""
    days = [as_of - timedelta(days=i) for i in range(DETECT_WINDOW_DAYS)]
    start = days[-1] - timedelta(days=SPIKE_HISTORY_DAYS)
    with session_scope(engine) as session:
        metrics = set(detectors.HARD_LIMITS) | detectors.SPIKE_METRICS
        table = store.load_metrics(session, metrics, start, as_of)
        hits = [hit for user_id, series in table.items()
                for hit in (*detectors.impossible_values(user_id, series, days),
                            *detectors.spikes(user_id, series, days))]
        steps = {user_id: series.get(detectors.SHARED_METRIC, {}) for user_id, series in table.items()}
        hits += detectors.shared_devices(steps, days)
        new = store.save_flags(session, hits)
    log.info("Fair play: %s new flags", new)
    return {"checked_users": len(table), "new_flags": new}


# --- reports and removal -------------------------------------------------------------

def _pact_days(session: Session, pact_id: int) -> tuple[date, date]:
    pact = store.get_pact(session, pact_id)
    if pact is None:
        raise FairPlayError("That pact doesn't exist.")
    return pact.start_date, pact.end_date


def _remove_member(session: Session, pact_id: int, user_id: int) -> bool:
    """Ask pact_services to remove the member. False if pact_services isn't available."""
    try:
        from pact_services import membership  # Reyan
    except ImportError:
        return False
    remove = getattr(membership, "remove", None)
    if remove is None:
        return False
    remove(session, pact_id, user_id)
    return True


def should_remove(session: Session, pact_id: int, user_id: int) -> bool:
    start, end = _pact_days(session, pact_id)
    others = store.active_member_ids(session, pact_id) - {user_id}
    if not others or not store.open_flags(session, user_id, start, end):
        return False
    reporters = store.reporters_of(session, user_id, pact_id) & others
    return len(reporters) >= max(1, REPORT_MIN_SHARE * len(others))


def report(session: Session, pact_id: int, reporter_id: int, reported_id: int, reason: str) -> ReportResult:
    if reason not in REASONS:
        raise FairPlayError("Pick one of the listed reasons.")
    if reporter_id == reported_id:
        raise FairPlayError("You can't report yourself.")
    _pact_days(session, pact_id)
    members = store.active_member_ids(session, pact_id)
    if reporter_id not in members or reported_id not in members:
        raise FairPlayError("You can only report members of a pact you're in.")
    if store.open_report(session, reporter_id, reported_id, pact_id):
        raise FairPlayError("You've already reported this member in this pact.")
    new = store.add_report(session, reporter_id, reported_id, pact_id, reason)
    if not should_remove(session, pact_id, reported_id):
        return ReportResult(new.id, removed=False, removal_pending=False)
    removed = _remove_member(session, pact_id, reported_id)
    if removed:
        store.resolve_reports(session, reported_id, pact_id)
        log.info("Fair play: member removed from pact %s", pact_id)
    return ReportResult(new.id, removed=removed, removal_pending=not removed)


# --- what people see -----------------------------------------------------------------

def pact_status(session: Session, pact_id: int, viewer_id: int) -> dict[int, dict]:
    """{member: {"under_review": bool, ...}} for a member of the pact.

    The viewer's own entry also lists which metrics and days looked unusual.
    """
    start, end = _pact_days(session, pact_id)
    members = store.active_member_ids(session, pact_id)
    if viewer_id not in members:
        raise FairPlayError("You can only see pacts you're in.")
    out = {}
    for member in members:
        flags = store.open_flags(session, member, start, end)
        entry: dict = {"under_review": bool(flags)}
        if member == viewer_id:
            entry["unusual"] = [{"day": f.day.isoformat(), "metric": f.metric, "kind": f.kind} for f in flags]
        out[member] = entry
    return out


def resolve_flag(session: Session, flag_id: int) -> bool:
    """Demo/moderator: clear a flag (e.g. a real marathon day). True if it existed."""
    return store.resolve_flag(session, flag_id)


def reasons() -> dict[str, str]:
    return dict(REASONS)
