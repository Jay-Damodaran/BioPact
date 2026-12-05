import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from coupon_catalog import service, store


@pytest.fixture(autouse=True)
def coupons_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    store.use_engine(engine)
    service.seed_offers()
    return engine
