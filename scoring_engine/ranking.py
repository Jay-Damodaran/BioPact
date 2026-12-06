"""Ranks pact members by total. Rank 1 = first place (gets the pact's reward)."""
from collections.abc import Sequence
from typing import Optional

from DB.pacts_DB.models import RankingMode
from scoring_engine.daily import MemberResult
from scoring_engine.spec import ScoringSpec

TIE_TOLERANCE = 1e-9


def lower_total_wins(spec: ScoringSpec, mode: RankingMode) -> bool:
    """Only raw ranking of a less-is-better goal ranks low totals first."""
    return mode is RankingMode.RAW and spec.lower_is_better


def rank_members(results: Sequence[MemberResult], lower_wins: bool) -> dict[int, int]:
    """user_id -> rank. Ties share a rank (1, 1, 3). Members with no total rank last."""
    def sort_key(r: MemberResult) -> tuple[bool, float]:
        total: Optional[float] = r.total
        if total is None:
            return (True, 0.0)
        return (False, total if lower_wins else -total)

    ordered = sorted(results, key=sort_key)
    ranks: dict[int, int] = {}
    for position, result in enumerate(ordered, start=1):
        previous = ordered[position - 2] if position > 1 else None
        same_as_previous = (
            previous is not None and previous.user_id in ranks
            and (previous.total is None) == (result.total is None)
            and (result.total is None or abs(previous.total - result.total) <= TIE_TOLERANCE)
        )
        ranks[result.user_id] = ranks[previous.user_id] if same_as_previous else position
    return ranks
