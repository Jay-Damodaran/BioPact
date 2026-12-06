"""Scores pacts from the database and writes DailyScore, PactStanding and Baseline.

Days are scored only once complete: by default up to yesterday (configs.TIMEZONE).
"""
import logging
from datetime import date, datetime, timedelta
from collections.abc import Sequence
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.engine import Engine
from sqlmodel import Session

import configs
from DB.engine import session_scope
from scoring_engine import store
from scoring_engine.daily import MemberResult, score_member
from scoring_engine.ranking import lower_total_wins, rank_members
from DB.pacts_DB.models import RankingMode
from scoring_engine.rule_adapter import RuleError, parse_rule, resolve_mode
from scoring_engine.spec import ScoringSpec

log = logging.getLogger(__name__)

BASELINE_LOOKBACK_DAYS = 28  # history before the pact used for baselines and load
RECOVERY_METRIC = "recovery_score"
ENDED_GRACE_DAYS = 3  # keep re-scoring a pact this long after it ends (late data)


def yesterday(tz_name: str = configs.TIMEZONE) -> date:
    return datetime.now(ZoneInfo(tz_name)).date() - timedelta(days=1)


def pact_days(start: date, end: date, as_of: date) -> list[date]:
    last = min(end, as_of)
    return [start + timedelta(days=i) for i in range((last - start).days + 1)]


def _rows(pact_id: int, results: list[MemberResult], ranks: dict[int, int], as_of: date,
          baseline_day: date) -> tuple[list, list, list]:
    scores = [{"pact_id": pact_id, "user_id": r.user_id, "day": d.day, "raw_value": d.raw_value,
               "progress": d.progress, "points": d.points, "excused": d.excused, "capped": d.capped}
              for r in results for d in r.days]
    standings = [{"pact_id": pact_id, "user_id": r.user_id, "as_of": as_of,
                  "total": r.total if r.total is not None else 0.0, "rank": ranks[r.user_id]}
                 for r in results]
    baselines = [{"user_id": r.user_id, "metric": metric, "as_of": baseline_day,
                  "center": b.center, "spread": b.spread, "n_days": b.n_days}
                 for r in results for metric, b in r.baselines.items()]
    return scores, standings, baselines


def score_members(session: Session, spec: ScoringSpec, mode: RankingMode, members: Sequence[int],
                  days: Sequence[date]) -> list[MemberResult]:
    """Score members over consecutive days, using the 28 days before as history. Writes nothing."""
    start = days[0]
    table = store.load_metrics(session, members, {*spec.metrics, RECOVERY_METRIC},
                               start - timedelta(days=BASELINE_LOOKBACK_DAYS), days[-1])
    results = []
    for user_id in members:
        mine = table.get(user_id, {})
        history = {m: {d: v for d, v in mine.get(m, {}).items() if d < start} for m in spec.metrics}
        values = {m: {d: v for d, v in mine.get(m, {}).items() if d >= start} for m in spec.metrics}
        results.append(score_member(spec, mode, user_id, days, values, history,
                                    mine.get(RECOVERY_METRIC, {})))
    return results


def score_pact(engine: Engine, pact_id: int, as_of: Optional[date] = None) -> list[MemberResult]:
    """Score one pact up to as_of (default: yesterday). Raises RuleError for unscorable rules."""
    as_of = as_of or yesterday()
    with session_scope(engine) as session:
        pact, rule, members = store.load_pact(session, pact_id)
        spec = parse_rule(rule.rule_json)
        mode = resolve_mode(spec, pact.ranking_mode)
        days = pact_days(pact.start_date, pact.end_date, as_of)
        if not days or not members:
            return []
        results = score_members(session, spec, mode, members, days)
        ranks = rank_members(results, lower_total_wins(spec, mode))

        scores, standings, baselines = _rows(pact_id, results, ranks, days[-1],
                                             pact.start_date - timedelta(days=1))
        store.save_daily_scores(session, scores)
        store.save_standings(session, standings)
        store.save_baselines(session, baselines)
    return results


def score_all(engine: Engine, as_of: Optional[date] = None) -> dict[str, int]:
    """Score every running or recently ended pact. Returns counts only."""
    as_of = as_of or yesterday()
    with session_scope(engine) as session:
        pact_ids = store.pacts_to_score(session, as_of, ENDED_GRACE_DAYS)
    scored = skipped = 0
    for pact_id in pact_ids:
        try:
            score_pact(engine, pact_id, as_of)
            scored += 1
        except RuleError as exc:
            log.warning("Pact %s not scored: %s", pact_id, exc)
            skipped += 1
    log.info("Scored %s pacts, skipped %s", scored, skipped)
    return {"scored": scored, "skipped": skipped}
