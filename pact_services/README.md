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

## Head-to-head races ("who runs the most miles this week")

A friend pact with `ranking_mode = raw` is a race: members are ranked by their real
numbers, and the leaderboard shows each person's total (e.g. "13.3 mi").

- **Sharing is agreed per pact.** Creating or joining a race needs `share_numbers: true`
  (`POST /pacts`, `POST /invites/{code}/accept`); without it the join is refused (403).
- **Never on private data.** Raw ranking is refused when the goal's main metric is private
  (heart rate, HRV, recovery and the others marked private in `DB/bioprofiles_DB/metrics.py`).
- **Totals** come from Jay's `DailyScore.points` (after his caps): the sum so far, or the
  daily average for lower-is-better goals. Days with no data and excused days are left out.
- **Matched groups:** a group where everyone is in the top fitness tier, has opted to share
  raw numbers in the consent screen, and has a higher-is-better goal races head-to-head.
  Similar levels compete on improvement; mixed levels on % of target.
- The goal's metric is read through Jay's `scoring_engine.rule_adapter.parse_rule`.

**Needs from others:** Bilal's goal checker must know `step_distance_mi`, `running_minutes`
and the other new metrics (it reads `DB/metric_catalogue.json`, which Jay hasn't exported
yet), and a saved rule for each of the four race goals in `app/js/main.js` (`RACES`).

## Goal eligibility (Jay's `check_eligibility`)

`create_pact`, `membership.join` and `matchmaking.enqueue` refuse (422) a goal relative to
the person's normal when they have no usable normal yet, or a "% of normal" goal when their
normal is zero. The message comes from `scoring_engine.interface.check_eligibility` and
mentions only the person's own data. `matchmaking.run` quietly skips queued people who are
no longer eligible.
