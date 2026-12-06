"""All database access for fair_play. The only writer of Report and Flag.

Flags and reports never hold health values: only kind, metric and a fixed reason code.
"""
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import Optional

from sqlmodel import Session, select

from DB.bioprofiles_DB.models import DailyMetric
from DB.fair_play_DB.models import Flag, Report
from DB.pacts_DB.models import MemberStatus, Pact, PactMember
from fair_play.detectors import FlagHit

MetricTable = dict[int, dict[str, dict[date, float]]]


def load_metrics(session: Session, metrics: Iterable[str], start: date, end: date) -> MetricTable:
    query = select(DailyMetric).where(DailyMetric.metric.in_(list(metrics)),
                                      DailyMetric.day >= start, DailyMetric.day <= end)
    table: MetricTable = defaultdict(lambda: defaultdict(dict))
    for row in session.exec(query):
        table[row.user_id][row.metric][row.day] = row.value
    return table


def save_flags(session: Session, hits: Iterable[FlagHit]) -> int:
    """Insert new flags, skipping ones already recorded. Returns how many were new."""
    hits = list(hits)
    if not hits:
        return 0
    existing = {(f.user_id, f.day, f.kind, f.metric) for f in session.exec(
        select(Flag).where(Flag.user_id.in_({h.user_id for h in hits})))}
    new = [Flag(user_id=h.user_id, day=h.day, kind=h.kind, metric=h.metric)
           for h in hits if (h.user_id, h.day, h.kind, h.metric) not in existing]
    session.add_all(new)
    session.flush()
    return len(new)


def open_flags(session: Session, user_id: int, start: date, end: date) -> list[Flag]:
    return list(session.exec(select(Flag).where(
        Flag.user_id == user_id, Flag.resolved == False,  # noqa: E712 (SQL comparison)
        Flag.day >= start, Flag.day <= end).order_by(Flag.day)))


def get_pact(session: Session, pact_id: int) -> Optional[Pact]:
    return session.get(Pact, pact_id)


def active_member_ids(session: Session, pact_id: int) -> set[int]:
    return set(session.exec(select(PactMember.user_id).where(
        PactMember.pact_id == pact_id, PactMember.status == MemberStatus.ACTIVE)))


def open_report(session: Session, reporter_id: int, reported_id: int, pact_id: int) -> Optional[Report]:
    return session.exec(select(Report).where(
        Report.reporter_id == reporter_id, Report.reported_user_id == reported_id,
        Report.pact_id == pact_id, Report.resolved == False)).first()  # noqa: E712


def add_report(session: Session, reporter_id: int, reported_id: int, pact_id: int, reason: str) -> Report:
    report = Report(reporter_id=reporter_id, reported_user_id=reported_id, pact_id=pact_id, reason=reason)
    session.add(report)
    session.flush()
    return report


def reporters_of(session: Session, reported_id: int, pact_id: int) -> set[int]:
    return set(session.exec(select(Report.reporter_id).where(
        Report.reported_user_id == reported_id, Report.pact_id == pact_id,
        Report.resolved == False)))  # noqa: E712


def resolve_reports(session: Session, reported_id: int, pact_id: int) -> None:
    for report in session.exec(select(Report).where(
            Report.reported_user_id == reported_id, Report.pact_id == pact_id)):
        report.resolved = True
        session.add(report)
    session.flush()


def resolve_flag(session: Session, flag_id: int) -> bool:
    flag = session.get(Flag, flag_id)
    if flag is None:
        return False
    flag.resolved = True
    session.add(flag)
    session.flush()
    return True
