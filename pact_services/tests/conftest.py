import pytest

from pact_services import integrations
from pact_services.tests.helpers import fresh_db


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    fresh_db()
    # These tests create goals as GoalRule rows. Once Bilal's goal_compiler is merged,
    # get_rule_info would ask his get_rule instead, so use the GoalRule path here.
    # (Bilal is moving his rules into GoalRule, which removes the need for this.)
    monkeypatch.setattr(integrations, "_goal_service", lambda: None)
    yield
