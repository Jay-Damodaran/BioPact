# /scoring_engine

**Owner:** Jay (Person 1: data + scoring)

Scores pacts against each goal's rule, ranks members (rank 1 wins the pact's reward),
keeps baselines, and puts people in fitness tiers for matchmaking. No AI: plain maths.
Design decisions: `DECISIONS.md` ("Ranking and rewards", "Scoring details", safeguards).

```bash
python -m scoring_engine                    # score running pacts up to yesterday, refresh tiers
python -m scoring_engine --as-of 2026-12-04
```

```python
from scoring_engine.run import score_pact, score_all
from scoring_engine.tiers import compute_tiers
```

| File | Job |
|---|---|
| `rule_adapter.py` | **The only code that reads goal_compiler's rule JSON** (Bilal's `schema.Rule`; example in its docstring). Rule → `ScoringSpec` |
| `spec.py` | `ScoringSpec`: conditions (absolute / % of normal / distance from normal), N of M days, ranking modes, caps, safeguards |
| `interface.py` | **For goal_compiler:** `preview`, `get_daily_values`, `get_baselines`, `get_low_recovery_dates`. Read-only |
| `baselines.py` | A person's normal: median and robust spread, from days before the pact |
| `safeguards.py` | Score caps per metric, load cap (1.5× usual week), excused rest days (≤ 33 recovery, max 2 a week) |
| `daily.py` | Points per day and totals for completion / improvement / raw |
| `ranking.py` | Rank 1 = first place; ties share a rank; no data ranks last |
| `replay.py`, `routes.py` | Season replay: real days ranked under every mode (`python -m scoring_engine.replay`, `GET /replay`) |
| `league.py` | Promotion/relegation after ended matched fitness pacts (writes `TierMove` + `UserTier`) |
| `tiers.py` | Fitness tiers 1-3 from steps, active minutes, workout minutes and resting HR |
| `run.py`, `store.py` | Reads pacts and metrics, writes `DailyScore`, `PactStanding`, `Baseline`, `UserTier` |

For other modules:
- **goal_compiler** calls `scoring_engine.interface` (user IDs are our `User.id`, as text or int).
  `preview(rule, user_id, days, mode)` scores a rule on past days exactly as a pact would and writes nothing.
- **pact_services** calls `interface.check_eligibility(rule, user_id)` before someone creates or joins a
  pact: `[]` means fine, otherwise messages to show them (no usable normal for a relative goal).
- **Settlement** reads `PactStanding` (latest `as_of`); `rank == 1` gets the reward.
- **The app** shows `progress`, `points` and `rank`. Never show another person's `raw_value`
  unless their consent allows it, and never raw `resting_hr_bpm`, `resting_hrv_ms` or `recovery_score`.
- **Matchmaking** reads `UserTier` (latest `as_of`, domain `fitness`).
- Pacts are scored by dates (started, and ended no more than 3 days ago), not by status.
  Only complete days are scored (up to yesterday).

Rules for this folder: see `ROLES.md` and `CLAUDE.md` at the repo root.
