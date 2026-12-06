"""An in-memory copy of the one database with 3 users (ids 1-3)."""
import pytest
from sqlmodel import Session

from DB.engine import IN_MEMORY, get_engine
from DB.users_DB.models import User
from user_defined_rewards import store


@pytest.fixture(autouse=True)
def rewards_db():
    engine = get_engine(IN_MEMORY)
    store.use_engine(engine)
    with Session(engine) as s:
        s.add_all([User(display_name=f"Person {i}") for i in range(1, 4)])
        s.commit()
    return engine
