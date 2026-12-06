import pytest

from pact_services.tests.helpers import fresh_db


@pytest.fixture(autouse=True)
def _db():
    fresh_db()
    yield
