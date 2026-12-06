"""The queue, and grouping strangers with the same goal and tier into groups of 4-6.
Widens the tier range when needed, falls back to percent-complete scoring.
Each group becomes a pact through creation and membership.

How grouping works, per goal:
1. Sort everyone waiting by tier (from scoring_engine; unknown tiers go last).
2. Make as many groups as possible, each MIN_GROUP..MAX_GROUP people. Groups are
   neighbours in tier order, so the tier range only widens as far as it has to.
3. Groups spanning at most one tier are ranked by improvement. Wider groups fall
   back to completion (% of each person's own target), as Jay's notes suggest.
4. Anyone left over keeps waiting for the next run.
"""
import math
from datetime import date
from typing import Optional

from sqlmodel import Session

from DB.pacts_DB.models import MatchQueueEntry, PactMode, RankingMode
from login_consent import service as consent
from pact_services import creation, integrations, membership, store
from pact_services.errors import PactError

MIN_GROUP = 4
MAX_GROUP = 6
MAX_TIER_SPREAD_FOR_IMPROVEMENT = 1


def enqueue(session: Session, user_id: int, goal_rule_id: int) -> MatchQueueEntry:
    rule = integrations.get_rule_info(session, goal_rule_id)
    if rule is None or not rule.trackable:
        raise PactError("Pick a goal the wristband can track first.")
    if not consent.has_consented(session, user_id):
        raise PactError("Please accept the data-sharing terms before finding a pact.", 403)
    problems = integrations.eligibility_problems(session, goal_rule_id, user_id)
    if problems:
        raise PactError(" ".join(problems))
    existing = store.waiting_entry(session, user_id, goal_rule_id)
    if existing:
        return existing
    return store.add_queue_entry(session, MatchQueueEntry(
        user_id=user_id, goal_rule_id=goal_rule_id,
        tier=integrations.latest_tier(session, user_id)))


def leave_queue(session: Session, user_id: int, goal_rule_id: int) -> None:
    entry = store.waiting_entry(session, user_id, goal_rule_id)
    if entry:
        store.remove_queue_entry(session, entry)


def group_sizes(n: int, min_size: int = MIN_GROUP, max_size: int = MAX_GROUP) -> list[int]:
    """Split n waiting people into as many full-enough groups as possible.

    >>> group_sizes(7)   # one group of 6, one person waits
    [6]
    >>> group_sizes(9)
    [5, 4]
    """
    if n < min_size:
        return []
    k = math.ceil(n / max_size)
    while k > 0 and n // k < min_size:
        k -= 1
    placed = min(n, k * max_size)
    base, extra = divmod(placed, k)
    return [base + 1 if i < extra else base for i in range(k)]


def _tier_key(entry: MatchQueueEntry) -> tuple:
    return (entry.tier is None, entry.tier or 0, entry.enqueued_at, entry.id)


def ranking_for(tiers: list[Optional[int]], all_share_numbers: bool = False,
                raw_allowed: bool = False) -> RankingMode:
    """How a matched group is ranked.

    - Everyone is in the top tier, agreed to share their numbers, and the goal isn't
      private data: raw numbers (a straight race: most miles wins).
    - Similar levels: improvement against each person's own normal.
    - Mixed levels: % of target.
    """
    known = [t for t in tiers if t is not None]
    all_top = bool(tiers) and len(known) == len(tiers) and min(known) >= integrations.TOP_TIER
    if all_top and all_share_numbers and raw_allowed:
        return RankingMode.RAW
    if not known or max(known) - min(known) <= MAX_TIER_SPREAD_FOR_IMPROVEMENT:
        return RankingMode.IMPROVEMENT
    return RankingMode.COMPLETION


def run(session: Session, today: date, min_size: int = MIN_GROUP,
        max_size: int = MAX_GROUP) -> list[int]:
    """Form pacts from the queue. Returns the new pact IDs. Safe to run repeatedly."""
    by_goal: dict[int, list[MatchQueueEntry]] = {}
    for entry in store.waiting_entries(session):
        by_goal.setdefault(entry.goal_rule_id, []).append(entry)

    new_pacts: list[int] = []
    for goal_rule_id, entries in by_goal.items():
        rule = integrations.get_rule_info(session, goal_rule_id)
        raw_allowed = bool(rule and rule.metric and not rule.private and not rule.lower_is_better)
        # Drop anyone who withdrew consent since joining the queue.
        entries = [e for e in entries if consent.has_consented(session, e.user_id)
                   and not integrations.eligibility_problems(session, goal_rule_id, e.user_id)]
        entries.sort(key=_tier_key)
        start = 0
        for size in group_sizes(len(entries), min_size, max_size):
            group = entries[start:start + size]
            start += size
            sharing = all(consent.shares_raw_values(session, e.user_id) for e in group)
            ranking = ranking_for([e.tier for e in group], sharing, raw_allowed)
            pact = creation.create_pact(
                session, creator_id=group[0].user_id, goal_rule_id=goal_rule_id,
                mode=PactMode.MATCHED, today=today, max_members=size, ranking_mode=ranking)
            for entry in group:
                membership.join(session, pact.id, entry.user_id, share_numbers=sharing)
                store.mark_matched(session, entry, pact.id)
            new_pacts.append(pact.id)
    return new_pacts
