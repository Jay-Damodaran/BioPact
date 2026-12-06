import asyncio

import pytest

from DB.pacts_DB.models import PactMode
from login_consent.db import session_scope
from messaging import hub, service
from pact_services import creation, membership
from pact_services.tests.helpers import TODAY, add_rule, add_user


def _pact_with(s, *names):
    ids = [add_user(s, n) for n in names]
    pact = creation.create_pact(s, ids[0], add_rule(s), PactMode.FRIENDS, today=TODAY)
    for uid in ids:
        membership.join(s, pact.id, uid)
    return pact.id, ids


def test_cheer_waits_until_recipient_connects_then_is_gone():
    with session_scope() as s:
        pact, (ana, bo) = _pact_with(s, "Ana", "Bo")
        assert service.send_cheer(s, ana, pact, bo, preset="proud") is False

    async def receive():
        queue = hub.connect(bo)
        cheer = queue.get_nowait()
        hub.disconnect(bo, queue)
        return cheer, hub.connect(bo).empty()

    cheer, empty_next_time = asyncio.run(receive())
    assert cheer == {"from_user_id": ana, "from_name": "Ana", "pact_id": pact,
                     "text": service.PRESETS["proud"]}
    assert empty_next_time  # delivered once, then dropped


def test_only_pact_members_can_cheer_each_other():
    with session_scope() as s:
        pact, (ana, bo) = _pact_with(s, "Ana", "Bo")
        outsider = add_user(s, "Cy")
        with pytest.raises(service.CheerError):
            service.send_cheer(s, outsider, pact, bo, preset="proud")
        with pytest.raises(service.CheerError):
            service.send_cheer(s, ana, pact, outsider, preset="proud")
        with pytest.raises(service.CheerError):
            service.send_cheer(s, ana, pact, ana, preset="proud")


def test_free_text_is_checked_and_rate_limited():
    with session_scope() as s:
        pact, (ana, bo) = _pact_with(s, "Ana", "Bo")
        with pytest.raises(service.CheerError):
            service.send_cheer(s, ana, pact, bo, text="x" * 101)
        with pytest.raises(service.CheerError):
            service.send_cheer(s, ana, pact, bo, preset="nope")
        for _ in range(service.RATE_LIMIT):
            service.send_cheer(s, ana, pact, bo, text="  go   go ")
        with pytest.raises(service.CheerError) as e:
            service.send_cheer(s, ana, pact, bo, text="go")
        assert e.value.status_code == 429
