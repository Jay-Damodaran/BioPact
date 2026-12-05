"""Shared test setup: an in-memory goal_DB and a fake Claude agent (no network, no cost)."""
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from goal_compiler import service, store
from goal_helpers import FakeAgent


@pytest.fixture(autouse=True)
def goal_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    store.use_engine(engine)
    yield engine
    service.set_agent(None)


@pytest.fixture
def fake_agent():
    agent = FakeAgent()
    service.set_agent(agent)
    return agent
