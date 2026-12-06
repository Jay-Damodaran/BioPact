from sqlmodel import select

from DB.engine import session_scope
from DB.pacts_DB.models import MemberStatus, Pact, PactMember
from demo import seed_pacts as demo
from demo import tidy_pacts
from demo.tests.test_seed_pacts import ANCHOR, engine  # noqa: F401 (fixture)


def _statuses(session, pact_id):
    return {m.user_id: m.status for m in session.exec(
        select(PactMember).where(PactMember.pact_id == pact_id))}


def _leftover_copy(engine, seeded):
    """What an earlier seed version left behind: a copy of Maya's won pact (same goal and
    dates, another creator) with Maya, Leo and a real participant in it."""
    from pact_services import store
    with session_scope(engine) as s:
        won = s.get(Pact, seeded["maya-won-steps"])
        ids = demo._demo_ids(s)
        real = next(iter(_statuses(s, seeded["real-week-steps"])))
        copy = Pact(goal_rule_id=won.goal_rule_id, mode=won.mode, ranking_mode=won.ranking_mode,
                    status=won.status, creator_id=ids["leo"], start_date=won.start_date,
                    end_date=won.end_date, max_members=5)
        s.add(copy)
        s.flush()
        for uid in (ids["leo"], ids["maya"], real):
            store.add_member(s, PactMember(pact_id=copy.id, user_id=uid))
        return copy.id, ids, real


def test_demo_people_leave_the_leftover_and_keep_their_won_pact(engine):
    seeded = {o.key: o.pact_id for o in demo.seed_pacts(engine, ANCHOR)}
    copy_id, ids, real = _leftover_copy(engine, seeded)

    preview = tidy_pacts.tidy(engine, dry_run=True)
    assert {(c.pact_id, c.user_id) for c in preview} == {(copy_id, ids["maya"]), (copy_id, ids["leo"])}
    with session_scope(engine) as s:  # a dry run changes nothing
        assert set(_statuses(s, copy_id).values()) == {MemberStatus.ACTIVE}

    tidy_pacts.tidy(engine)
    with session_scope(engine) as s:
        left = _statuses(s, copy_id)
        assert left[ids["maya"]] == left[ids["leo"]] == MemberStatus.LEFT
        assert left[real] == MemberStatus.ACTIVE  # real people's results stay
        for pact_id in seeded.values():  # seeded pacts, incl. Maya's win, untouched
            assert set(_statuses(s, pact_id).values()) == {MemberStatus.ACTIVE}
    assert tidy_pacts.tidy(engine) == []  # rerunning does nothing


def test_nothing_to_tidy_without_leftovers(engine):
    demo.seed_pacts(engine, ANCHOR)
    assert tidy_pacts.tidy(engine) == []
