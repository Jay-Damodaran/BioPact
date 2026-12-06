"""Shared test setup for Reyan's modules: an in-memory database with a few users."""
from datetime import date

from DB.engine import get_engine
from DB.goal_DB.models import GoalRule
from DB.users_DB.models import User
from login_consent import db, service as users, sessions
from messaging import hub, service as cheers

TODAY = date(2026, 12, 5)


def fresh_db():
    db.use_engine(get_engine(":memory:"))
    sessions.clear_all()
    hub.clear_all()
    cheers.reset_rate_limits()


def add_rule(session, text="Walk more than my normal", measurable=True, approved=True) -> int:
    rule = GoalRule(goal_text=text, normalized_text=text.lower(), rule_json="{}",
                    measurable=measurable, user_approved=approved)
    session.add(rule)
    session.flush()
    return rule.id


def add_user(session, name="Ana", consent=True) -> int:
    user = User(display_name=name)
    session.add(user)
    session.flush()
    if consent:
        users.record_consent(session, user.id, share_progress=True, share_raw_values=False)
    return user.id
