"""Take demo people out of leftover copies of the demo pacts, so their pact lists show
each demo pact once.

    python -m demo.tidy_pacts [--dry-run]

A leftover is a pact with the same goal and dates as one of seed_pacts' pacts that is
not that pact (an earlier version of the plan made it). Demo people leave it through
pact_services, as they would in the app. Real participants stay, so their results and
rewards are untouched. The seeded pacts themselves, including Maya's won pact, are never
changed. Safe to rerun.
"""
import argparse
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from DB.engine import get_engine, session_scope
from DB.pacts_DB.models import MemberStatus, Pact, PactMember
from demo.seed_pacts import PLANS, _demo_ids, _exists, _rule_ids, saved_anchor, use_engine_everywhere


@dataclass(frozen=True)
class Left:
    pact_id: int
    user_id: int
    name: str


def seeded_pacts(session: Session, rules: dict[str, tuple[int, str]]) -> list[Pact]:
    """The pacts seed_pacts made and would keep (one per plan, where it exists)."""
    anchor = saved_anchor(session, rules)
    if anchor is None:
        return []
    demo = _demo_ids(session)
    pacts = []
    for plan in PLANS:
        if plan.rule_title not in rules or any(k not in demo for k in plan.demo_members):
            continue
        creator = demo[plan.demo_members[0]] if plan.demo_members else None
        pact_id = _exists(session, plan, creator, rules[plan.rule_title][0],
                          anchor + timedelta(days=plan.start))
        if pact_id:
            pacts.append(session.get(Pact, pact_id))
    return pacts


def leftovers(session: Session, keep: list[Pact]) -> list[Pact]:
    """Pacts with the same goal and dates as a kept pact, other than the kept ones."""
    keep_ids = {p.id for p in keep}
    found = {}
    for pact in keep:
        for other in session.exec(select(Pact).where(
                Pact.goal_rule_id == pact.goal_rule_id, Pact.start_date == pact.start_date,
                Pact.end_date == pact.end_date)):
            if other.id not in keep_ids:
                found[other.id] = other
    return sorted(found.values(), key=lambda p: p.id)


def tidy(engine: Engine, dry_run: bool = False) -> list[Left]:
    from DB.users_DB.models import User
    from pact_services import membership
    use_engine_everywhere(engine)
    rules = _rule_ids()
    with session_scope(engine) as session:
        demo_ids = set(_demo_ids(session).values())
        out = []
        for pact in leftovers(session, seeded_pacts(session, rules)):
            members = session.exec(select(PactMember).where(
                PactMember.pact_id == pact.id, PactMember.status == MemberStatus.ACTIVE))
            for member in [m for m in members if m.user_id in demo_ids]:
                out.append(Left(pact.id, member.user_id, session.get(User, member.user_id).display_name))
                if not dry_run:
                    membership.leave(session, pact.id, member.user_id)
        if dry_run:
            session.rollback()
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Take demo people out of leftover demo pacts.")
    parser.add_argument("--dry-run", action="store_true", help="only list what would change")
    args = parser.parse_args()
    changes = tidy(get_engine(), dry_run=args.dry_run)
    verb = "would leave" if args.dry_run else "left"
    for c in changes:
        print(f"{c.name} {verb} pact {c.pact_id}")
    if not changes:
        print("Nothing to tidy: every demo person is in each demo pact once.")


if __name__ == "__main__":
    main()
