"""All database reads and writes made by scoring_engine.

Writes (scoring_engine is the only writer): DailyScore, PactStanding, Baseline, UserTier.
Reads: Pact, PactMember, GoalRule, DailyMetric.
"""
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from typing import Any

from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, SQLModel, select

from DB.bioprofiles_DB.models import Baseline, DailyMetric, UserTier
from DB.common import utc_now
from DB.goal_DB.models import GoalRule
from DB.pacts_DB.models import MemberStatus, Pact, PactMember
from DB.scores_DB.models import DailyScore, PactStanding

# user_id -> metric -> day -> value
MetricTable = dict[int, dict[str, dict[date, float]]]


def _upsert(session: Session, model: type[SQLModel], rows: Sequence[dict[str, Any]],
            keys: Sequence[str]) -> None:
    if not rows:
        return
    stmt = insert(model).values([{**row, "computed_at": utc_now()} for row in rows])
    updates = {col: stmt.excluded[col] for col in rows[0] if col not in keys}
    session.exec(stmt.on_conflict_do_update(index_elements=list(keys),
                                            set_={**updates, "computed_at": stmt.excluded.computed_at}))


def load_pact(session: Session, pact_id: int) -> tuple[Pact, GoalRule, list[int]]:
    pact = session.get(Pact, pact_id)
    if pact is None:
        raise LookupError(f"Pact {pact_id} not found")
    rule = session.get(GoalRule, pact.goal_rule_id)
    members = session.exec(select(PactMember.user_id).where(
        PactMember.pact_id == pact_id, PactMember.status == MemberStatus.ACTIVE)).all()
    return pact, rule, list(members)


def pacts_to_score(session: Session, as_of: date, grace_days: int) -> list[int]:
    """Pacts that have started and ended no more than grace_days before as_of.

    Chosen by dates, not status, so scoring works before pact lifecycle exists.
    """
    query = select(Pact.id).where(Pact.start_date <= as_of,
                                  Pact.end_date >= as_of - timedelta(days=grace_days))
    return list(session.exec(query).all())


def load_metrics(session: Session, user_ids: Iterable[int], metrics: Iterable[str],
                 start: date, end: date) -> MetricTable:
    query = select(DailyMetric).where(
        DailyMetric.user_id.in_(list(user_ids)), DailyMetric.metric.in_(list(metrics)),
        DailyMetric.day >= start, DailyMetric.day <= end)
    table: MetricTable = defaultdict(lambda: defaultdict(dict))
    for row in session.exec(query):
        table[row.user_id][row.metric][row.day] = row.value
    return table


def save_daily_scores(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    _upsert(session, DailyScore, rows, ("pact_id", "user_id", "day"))


def save_standings(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    _upsert(session, PactStanding, rows, ("pact_id", "user_id", "as_of"))


def save_baselines(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    _upsert(session, Baseline, rows, ("user_id", "metric", "as_of"))


def save_tiers(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    _upsert(session, UserTier, rows, ("user_id", "domain", "as_of"))
