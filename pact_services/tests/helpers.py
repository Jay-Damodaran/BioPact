"""Shared test setup for Reyan's modules: an in-memory database with a few users."""
import json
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


def rule_json(metric="step_distance_mi", comparator="at_least", target_kind="absolute",
              target=1.0) -> str:
    """A rule in goal_compiler's format with one condition (for head-to-head tests)."""
    return json.dumps({"status": "ok", "category": "movement", "title": "Race", "summary": "Race",
                       "user_message": "", "days_required": 7, "period_days": 7,
                       "rest_day_credit": False,
                       "conditions": [{"metric": metric, "comparator": comparator,
                                       "target_kind": target_kind, "target": target}]})


def add_rule(session, text="Walk more than my normal", measurable=True, approved=True,
             rule=None) -> int:
    """A goal row. The default rule is valid, so goal_compiler's get_rule accepts it too."""
    rule = rule if rule is not None else rule_json()
    rule = GoalRule(goal_text=text, normalized_text=text.lower(), rule_json=rule,
                    measurable=measurable, user_approved=approved)
    session.add(rule)
    session.flush()
    return rule.id


def add_user(session, name="Ana", consent=True, share_raw=False) -> int:
    user = User(display_name=name)
    session.add(user)
    session.flush()
    if consent:
        users.record_consent(session, user.id, share_progress=True, share_raw_values=share_raw)
    return user.id
