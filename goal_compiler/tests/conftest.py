"""Shared test setup: an in-memory copy of the one database and a fake Claude agent (no network, no cost)."""
import pytest

from DB.engine import IN_MEMORY, get_engine
from goal_compiler import service, store
from goal_helpers import FakeAgent


@pytest.fixture(autouse=True)
def goal_db():
    engine = get_engine(IN_MEMORY)
    store.use_engine(engine)
    yield engine
    service.set_agent(None)


@pytest.fixture
def fake_agent():
    agent = FakeAgent()
    service.set_agent(agent)
    return agent
