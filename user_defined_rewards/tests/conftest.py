import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from user_defined_rewards import store


@pytest.fixture(autouse=True)
def rewards_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    store.use_engine(engine)
    return engine
