# /pact_services

**Owner:** Reyan (Person 3: app + social)

Joining pacts, inviting friends, solo pacts, matchmaking, the open → active → ended cycle,
and end-of-pact settlement. Call graph: ARCHITECTURE.md section 2.

| File | What it does |
|---|---|
| `store.py` | The only code that writes pacts_DB (`Pact`, `PactMember`, `Invite`, `MatchQueueEntry`, `RewardGrant`) |
| `creation.py` | Goal rule → new pact. Solo and matched pacts start today; friend pacts tomorrow (so friends can join) |
| `membership.py` | Join (checks consent, capacity, status), leave, `remove` (for fair_play), `is_member` |
| `invites.py` | 6-character codes, one friend each, valid 3 days |
| `matchmaking.py` | Queue + groups of 4–6 by tier. Tier spread ≤ 1 → `improvement`, wider → `completion` |
| `lifecycle.py` | `advance(today)` starts and ends pacts (main.py runs it every 10 min); `end_now` for the demo |
| `settlement.py` | Places from scoring_engine's `PactStanding`, 1st place → `RewardGrant`, team result, then Bilal's coupons and friend rewards |
| `integrations.py` | Every call into Jay's tables and Bilal's modules, in one file |
| `routes.py` | HTTP endpoints (below), no logic |

## For Jay
- **I read:** `PactStanding` (latest `as_of` per pact) for places, `DailyScore` for days with data
  (`raw_value` not null) and days met (`progress >= 1`), `UserTier` (domain `fitness`) for matchmaking.
  Tell me if `progress >= 1` isn't the right meaning of "met the goal that day".
- **fair_play:** call `pact_services.membership.remove(session, pact_id, user_id)`.
- **Promotion/relegation** after a matched pact: yours, since scoring_engine owns `UserTier`.

## For Bilal
- `membership.is_member(pact_id, user_id) -> bool` exists (str or int IDs).
- Settlement calls `coupon_catalog.service.issue_rewards(PactOutcome)` and
  `user_defined_rewards.service.resolve(...)` when your modules are present.
  `reward_choice` = `"chosen"` if `Pact.reward_coupon_id` is set, else `"surprise"`.
- Creation calls `goal_compiler.service.get_rule(rule_id)` and only accepts `trackable` rules.

## Endpoints (all need login)

| Method | Path | |
|---|---|---|
| GET | `/pacts/mine` | my pacts with leaderboard (places and points only) |
| POST | `/pacts` | `{goal_rule_id, mode: solo\|friends, ranking_mode?, period_days?, max_members?, reward_coupon_id?, reward_is_surprise?}` |
| GET | `/pacts/{id}` | members only |
| POST | `/pacts/{id}/leave` · PUT `/pacts/{id}/target` | |
| POST | `/pacts/{id}/invites` | `{code, expires_at}` |
| GET | `/invites/{code}` · POST `/invites/{code}/accept` | preview, then join |
| GET / POST | `/match/queue` | `{goal_rule_id}`; DELETE `/match/queue/{goal_rule_id}` to cancel |
| POST | `/demo/match/run`, `/demo/advance`, `/demo/pacts/{id}/end` | only with `DEMO_MODE=true` |

## Tests
`python -m pytest pact_services -q`
