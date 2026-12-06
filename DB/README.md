# /DB

**Owner:** Jay (Person 1: data + scoring)

One SQLite file (`DB/data/biopact.db`, not in git) holding every logical store. This
folder holds the table models only; each table has one writing module.

```python
from DB.engine import get_engine, init_db, session_scope
engine = get_engine()          # get_engine(":memory:") in tests
init_db(engine)                # creates missing tables
with session_scope(engine) as session:   # commits, or rolls back on error
    ...
```

| Module | Tables | Written by |
|---|---|---|
| `users_DB/models.py` | `User`, `Consent`, `Credential` (email + password hash) | login_consent |
| `bioprofiles_DB/models.py` | `DailyMetric` | data_sync |
| `bioprofiles_DB/models.py` | `Baseline`, `UserTier` | scoring_engine |
| `goal_DB/models.py` | `GoalRule` | goal_compiler |
| `pacts_DB/models.py` | `Pact`, `PactMember`, `Invite`, `MatchQueueEntry`, `RewardGrant` | pact_services/store.py |
| `coupons_DB/models.py` | `Coupon` / `FriendReward` | coupon_catalog / user_defined_rewards |
| `scores_DB/models.py` | `DailyScore`, `PactStanding` | scoring_engine |
| `fair_play_DB/models.py` | `Report`, `Flag` | fair_play |

Notes:
- `User.id` is the only user ID allowed in URLs or the browser. `sensorbio_user_id` stays server-side.
- `DailyMetric` is one row per (user, day, metric), so new metrics need no schema change.
- `GoalRule.rule_json` belongs to goal_compiler. scoring_engine reads it only through its rule adapter.
- Never put health values in `Report.reason` or `Flag` fields.
- Need a column changed? Message Jay rather than editing the models.

Rules for this folder: see `ROLES.md` and `CLAUDE.md` at the repo root.
