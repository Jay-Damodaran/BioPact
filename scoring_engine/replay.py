"""Season replay: the participants' real days, ranked under every ranking mode.

The demo story (competition_notes.md): fair scoring crowns different winners than raw
totals. This is read-only: it creates no pacts, records no consent and stores nothing.

- Real participants appear only as "Participant N" (numbered by our user ID, stable
  between runs). Names never leave this module. Demo people keep their demo names.
- Totals are shown per mode: raw keeps the metric's unit (only for metrics that aren't
  private), completion is a percent, improvement is "SDs above their own normal".
- Only the preset goals in PRESETS can be replayed, so the endpoint can't be used to
  probe arbitrary rules against real people's data.

    python -m scoring_engine.replay [--goal steps|sleep] [--days 6] [--with-demo]
"""
import argparse
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from DB.bioprofiles_DB.metrics import CATALOGUE
from DB.engine import get_engine, init_db, session_scope
from DB.pacts_DB.models import RankingMode
from DB.users_DB.models import User
from scoring_engine.daily import MemberResult
from scoring_engine.ranking import lower_total_wins, rank_members
from scoring_engine.rule_adapter import parse_rule
from scoring_engine.run import score_members, yesterday
from scoring_engine.spec import ALL_MODES, ScoringSpec

DEMO_PREFIX = "demo:"  # data_sync.seed's demo people (not imported: data_sync is upstream)
DEFAULT_DAYS = 6
MAX_DAYS = 28


def _rule(metric: str, target: float, title: str) -> dict[str, Any]:
    return {"status": "ok", "title": title, "summary": title, "category": "", "user_message": "",
            "conditions": [{"metric": metric, "comparator": "at_least", "target_kind": "absolute",
                            "target": target}],
            "days_required": 7, "period_days": 7, "rest_day_credit": False}


PRESETS: dict[str, dict[str, Any]] = {
    "steps": _rule("steps", 8000, "8,000 steps a day"),
    "sleep": _rule("sleep_duration_min", 420, "7 hours of sleep a night"),
}


def _names(session: Session, include_demo: bool) -> dict[int, str]:
    """user_id -> name to show. Real people get stable pseudonyms; demo people their own name."""
    users = list(session.exec(select(User).order_by(User.id)))
    out, n = {}, 0
    for user in users:
        if (user.sensorbio_user_id or "").startswith(DEMO_PREFIX):
            if include_demo:
                out[user.id] = user.display_name
        else:
            n += 1
            out[user.id] = f"Participant {n}"
    return out


def _shown_total(spec: ScoringSpec, mode: RankingMode, total: float) -> dict[str, Any]:
    if mode is RankingMode.COMPLETION:
        return {"total": round(total * 100), "unit": "% of goal"}
    if mode is RankingMode.IMPROVEMENT:
        return {"total": round(total, 2), "unit": "SDs above their own normal"}
    info = CATALOGUE[spec.primary.metric]
    if info.private:
        return {"total": None, "unit": None}  # rank only: private values are never shown
    unit = spec.primary.metric.replace("_", " ") if info.unit == "count" else info.unit  # "steps"
    return {"total": round(total, 1), "unit": f"{unit} per day"}


def _ranking(spec: ScoringSpec, mode: RankingMode, results: Sequence[MemberResult],
             names: dict[int, str]) -> list[dict[str, Any]]:
    ranks = rank_members(results, lower_total_wins(spec, mode))
    rows = [{"name": names[r.user_id], "rank": ranks[r.user_id],
             "days_with_data": sum(d.raw_value is not None for d in r.days),
             **_shown_total(spec, mode, r.total)}
            for r in results if r.total is not None]
    return sorted(rows, key=lambda row: (row["rank"], row["name"]))


def season_replay(engine: Engine, goal: str = "steps", days: int = DEFAULT_DAYS,
                  end: Optional[date] = None, include_demo: bool = False) -> dict[str, Any]:
    """Rank everyone with data on the preset goal over the last `days` days, in every mode."""
    if goal not in PRESETS:
        raise ValueError(f"goal must be one of: {', '.join(PRESETS)}")
    if not 2 <= days <= MAX_DAYS:
        raise ValueError(f"days must be from 2 to {MAX_DAYS}")
    end = end or yesterday()
    window = [end - timedelta(days=i) for i in range(days - 1, -1, -1)]
    spec = parse_rule(PRESETS[goal])
    with session_scope(engine) as session:
        names = _names(session, include_demo)
        rankings = {}
        for mode in ALL_MODES:
            results = [r for r in score_members(session, spec, mode, list(names), window)
                       if any(d.raw_value is not None for d in r.days)]
            rankings[mode.value] = _ranking(spec, mode, results, names)
    winners = {mode: sorted(row["name"] for row in rows if row["rank"] == 1)
               for mode, rows in rankings.items()}
    return {
        "goal": PRESETS[goal]["title"],
        "start": window[0].isoformat(), "end": window[-1].isoformat(),
        "people": len(rankings[RankingMode.RAW.value]),
        "winners": winners,
        "winners_differ": len({tuple(w) for w in winners.values()}) > 1,
        "rankings": rankings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay real days under every ranking mode.")
    parser.add_argument("--goal", choices=sorted(PRESETS), default="steps")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--end", type=date.fromisoformat, default=None)
    parser.add_argument("--with-demo", action="store_true", help="include the demo people")
    args = parser.parse_args()
    engine = get_engine()
    init_db(engine)
    out = season_replay(engine, args.goal, args.days, args.end, args.with_demo)
    print(f"{out['goal']}, {out['start']} to {out['end']}, {out['people']} people")
    for mode, rows in out["rankings"].items():
        top = ", ".join(f"{r['rank']}. {r['name']}" for r in rows[:3])
        print(f"  {mode:<12} winner(s): {', '.join(out['winners'][mode])}   top 3: {top}")
    print("  different winners across modes:", out["winners_differ"])


if __name__ == "__main__":
    main()
