import pytest

from pact_services.tests.helpers import fresh_db


@pytest.fixture(autouse=True)
def _db():
    from login_consent import service
    fresh_db()
    service.clear_failures()
    yield
