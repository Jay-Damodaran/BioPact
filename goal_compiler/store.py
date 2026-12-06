"""All reads and writes of compiled goal rules: the saved-rule cache and approval flags.

The table is Jay's `GoalRule` model (`DB/goal_DB/models.py`) in the one database file.
goal_compiler is its only writer. Other modules load a rule with goal_compiler.service.get_rule();
the scoring engine reads `rule_json` only through its rule adapter.

Column use:
    goal_text         what the user typed
    normalized_text   the cache lookup key (service.normalize_goal)
    rule_json         a schema.Rule as JSON (status and category live inside it)
    measurable        True when the rule can be tracked (status ok / unsafe_softened)
    user_approved     None = waiting for the user, True = approved, False = rejected
    rejection_note    why the user rejected it; shown to the compiler next time
"""
from typing import List, Optional

from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from DB.engine import get_engine as database_engine
from DB.engine import init_db
from DB.goal_DB.models import GoalRule
from goal_compiler.schema import Rule

_engine: Optional[Engine] = None


def get_engine() -> Engine:
    if _engine is None:
        use_engine(database_engine())
    return _engine


def use_engine(engine: Engine) -> None:
    """Point this module at a database (tests pass an in-memory one) and create missing tables."""
    global _engine
    _engine = engine
    init_db(engine)


def rule_of(row: GoalRule) -> Optional[Rule]:
    """The row's rule, or None if its JSON isn't a valid Rule (e.g. a hand-made test row)."""
    try:
        return Rule.model_validate_json(row.rule_json)
    except ValidationError:
        return None


def _usable(row: GoalRule) -> bool:
    rule = rule_of(row)
    return rule is not None and rule.trackable


def save_rule(goal_text: str, normalized: str, rule: Rule, user_approved: Optional[bool] = None) -> GoalRule:
    row = GoalRule(goal_text=goal_text, normalized_text=normalized, rule_json=rule.model_dump_json(),
                   measurable=rule.trackable, user_approved=user_approved)
    with Session(get_engine()) as s:
        s.add(row)
        s.commit()
        s.refresh(row)
        return row


def get_row(rule_id: int, session: Optional[Session] = None) -> Optional[GoalRule]:
    """The saved rule, or None. Pass the caller's session to read inside its transaction."""
    if session is not None:
        row = session.get(GoalRule, rule_id)
        return row if row is not None and rule_of(row) is not None else None
    with Session(get_engine()) as s:
        row = s.get(GoalRule, rule_id)
        return row if row is not None and rule_of(row) is not None else None


def find_reusable(normalized: str) -> Optional[GoalRule]:
    """A saved, trackable rule for exactly this goal that nobody rejected: approved first, then newest."""
    with Session(get_engine()) as s:
        rows = s.exec(select(GoalRule).where(GoalRule.normalized_text == normalized)).all()
    usable = [r for r in rows if r.user_approved is not False and _usable(r)]
    usable.sort(key=lambda r: (r.user_approved is True, r.id), reverse=True)
    return usable[0] if usable else None


def list_rows(approved_only: bool = False, limit: int = 200) -> List[GoalRule]:
    with Session(get_engine()) as s:
        q = select(GoalRule).order_by(GoalRule.id.desc()).limit(limit)
        if approved_only:
            q = q.where(GoalRule.user_approved == True)  # noqa: E712 (SQL comparison)
        return [r for r in s.exec(q).all() if rule_of(r) is not None]


def rejection_notes(normalized: str, limit: int = 5) -> List[str]:
    """Why users rejected earlier rules for this goal, newest first."""
    with Session(get_engine()) as s:
        rows = s.exec(
            select(GoalRule)
            .where(GoalRule.normalized_text == normalized, GoalRule.user_approved == False)  # noqa: E712
            .order_by(GoalRule.id.desc())
            .limit(limit)
        ).all()
    notes = []
    for r in rows:
        rule = rule_of(r)
        if rule is not None:
            notes.append(f"Rejected rule: {rule.summary} Reason: {r.rejection_note or 'no reason given'}")
    return notes


def set_approval(rule_id: int, approved: bool, note: str = "") -> Optional[GoalRule]:
    with Session(get_engine()) as s:
        row = s.get(GoalRule, rule_id)
        if row is None or rule_of(row) is None:
            return None
        row.user_approved = approved
        row.rejection_note = None if approved else (note or None)
        s.add(row)
        s.commit()
        s.refresh(row)
        return row
