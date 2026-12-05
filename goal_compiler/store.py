"""All reads and writes to goal_DB (compiled rules, the saved-rule cache, approval flags).

goal_compiler is the only module that writes goal_DB. Other modules read rules through
goal_compiler.get_rule(), not by querying the table.

The table lives in configs.GOAL_DB_PATH. Jay owns the DB folder; if he moves table
models into DB/goal_DB, this file is the only one that changes.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import event
from sqlmodel import Field, Session, SQLModel, create_engine, select

import configs
from goal_compiler.schema import Rule


def _now() -> datetime:
    return datetime.now(timezone.utc)


class GoalRuleRow(SQLModel, table=True):
    __tablename__ = "goal_rules"

    id: Optional[int] = Field(default=None, primary_key=True)
    goal_text: str
    normalized_goal: str = Field(index=True)
    status: str
    category: str
    rule_json: str
    source: str  # seed | compiled | precheck
    user_approved: Optional[bool] = Field(default=None)  # None = waiting for the user
    feedback: str = ""  # why a user rejected it; shown to the compiler next time
    times_used: int = 0
    model: str = ""
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    def rule(self) -> Rule:
        return Rule.model_validate_json(self.rule_json)


_engine = None


def _sqlite_pragmas(dbapi_connection, _record):
    cur = dbapi_connection.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def make_engine(url: Optional[str] = None):
    if url is None:
        configs.GOAL_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{configs.GOAL_DB_PATH}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _sqlite_pragmas)
    return engine


def get_engine():
    global _engine
    if _engine is None:
        use_engine(make_engine())
    return _engine


def use_engine(engine) -> None:
    """Point this module at a database (tests pass an in-memory one) and create its table."""
    global _engine
    _engine = engine
    SQLModel.metadata.create_all(engine, tables=[GoalRuleRow.__table__])


def save_rule(goal_text: str, normalized: str, rule: Rule, source: str, model: str = "",
              user_approved: Optional[bool] = None) -> GoalRuleRow:
    row = GoalRuleRow(
        goal_text=goal_text, normalized_goal=normalized, status=rule.status, category=rule.category,
        rule_json=rule.model_dump_json(), source=source, model=model, user_approved=user_approved,
    )
    with Session(get_engine()) as s:
        s.add(row)
        s.commit()
        s.refresh(row)
        return row


def get_row(rule_id: int) -> Optional[GoalRuleRow]:
    with Session(get_engine()) as s:
        return s.get(GoalRuleRow, rule_id)


def find_reusable(normalized: str) -> Optional[GoalRuleRow]:
    """A saved rule for exactly this goal that nobody rejected: approved first, then most used."""
    with Session(get_engine()) as s:
        rows = s.exec(
            select(GoalRuleRow).where(GoalRuleRow.normalized_goal == normalized)
        ).all()
    usable = [r for r in rows if r.user_approved is not False and r.status in ("ok", "unsafe_softened")]
    usable.sort(key=lambda r: (r.user_approved is True, r.times_used, r.id), reverse=True)
    return usable[0] if usable else None


def list_rows(approved_only: bool = False, limit: int = 200) -> List[GoalRuleRow]:
    with Session(get_engine()) as s:
        q = select(GoalRuleRow).order_by(GoalRuleRow.id.desc()).limit(limit)
        if approved_only:
            q = q.where(GoalRuleRow.user_approved == True)  # noqa: E712 (SQL comparison)
        return list(s.exec(q).all())


def rejection_notes(normalized: str, limit: int = 5) -> List[str]:
    """Why users rejected earlier rules for this goal, newest first."""
    with Session(get_engine()) as s:
        rows = s.exec(
            select(GoalRuleRow)
            .where(GoalRuleRow.normalized_goal == normalized, GoalRuleRow.user_approved == False)  # noqa: E712
            .order_by(GoalRuleRow.id.desc())
            .limit(limit)
        ).all()
    return [f"Rejected rule: {r.rule().summary} Reason: {r.feedback or 'no reason given'}" for r in rows]


def set_approval(rule_id: int, approved: bool, feedback: str = "") -> Optional[GoalRuleRow]:
    with Session(get_engine()) as s:
        row = s.get(GoalRuleRow, rule_id)
        if row is None:
            return None
        row.user_approved = approved
        row.feedback = feedback
        row.updated_at = _now()
        s.add(row)
        s.commit()
        s.refresh(row)
        return row


def mark_used(rule_id: int) -> None:
    with Session(get_engine()) as s:
        row = s.get(GoalRuleRow, rule_id)
        if row is not None:
            row.times_used += 1
            s.add(row)
            s.commit()
