# Design decisions

Decisions the team has made, newest section last. `competition_notes.md` holds
research and proposals; this file holds what we actually decided. If something here
conflicts with the notes, this file wins. Add a line when you decide something.

## Data and storage (Jay, Dec 5)

- **One SQLite file** (`DB/data/biopact.db`) holds every logical store (goal, bioprofiles,
  pacts, coupons, scores, users, fair play). Table models live in `DB/` (see `DB/README.md`).
- **Our own user ID.** `User.id` is ours and is the only user ID allowed in URLs, API
  responses or the browser. `User.sensorbio_user_id` stays on the server; `data_sync`
  uses it to map SensorBio data to users. For the demo, `data_sync` creates a user for
  each person in the SensorBio org.
- **Daily metrics are one row per (user, day, metric)**, so any metric the goal compiler
  picks can be stored without a schema change.

## Goal rules and the agent (Jay + Bilal, Dec 5)

- `goal_compiler` writes rules to `GoalRule` (goal_DB). The rule JSON format is Bilal's.
- **The rule JSON is read in one place only:** `scoring_engine`'s rule adapter turns it into
  an internal spec. When Bilal's format changes, only the adapter changes.
- **The agent is the backup, not the default.** Suggested matching order (Bilal's call to build):
  1. Cache the rule's *shape*, not its numbers ("sleep ≥ N h/night"); N is filled in from the user's text.
  2. Exact match on normalised text, then keyword/fuzzy match (standard library, no new dependency).
  3. If several saved rules are close, the cheap model (Haiku) picks one or says "none".
  4. If nothing fits, the full agent writes a new rule, which is saved for next time.
  5. Users approve or reject a rule; rejections set `user_approved=False` with a note.
- No vector search for now: Anthropic has no embeddings API, and the alternatives add a
  large dependency or send goal text to another company. Keyword match, then a Haiku
  check, handles "at least 8 h" vs "less than 8 h", which vector similarity gets wrong.

## Ranking and rewards (Jay, Dec 5)

- **Rewards go to 1st place.** The pact creator chooses the reward (sponsor coupon or friend
  reward) and may hide it as a surprise until the pact ends (`Pact.reward_is_surprise`).
- **Ranking mode is per pact:** `raw` (raw performance), `improvement` (change vs the
  person's own baseline) or `completion` (% of target reached).
  - The agent's rule lists which modes make sense for the goal, plus a default.
  - The creator picks one when creating the pact (`Pact.ranking_mode`; empty = the rule's default).
  - Matched pacts have no creator; matchmaking sets the mode (likely `improvement`).
- **The scoring engine does what the rule and pact say.** It has no built-in opinion on, for
  example, sleep hours vs sleep regularity. The goal decides.
- **A baseline** is a person's normal for a metric (median of recent days), with their
  typical day-to-day variation. Used for `improvement` ranking and for caps.

## Healthy-play safeguards in the scoring engine (Jay, Dec 5)

- **Score caps:** past a ceiling, more stops earning points (an optional cap in the rule, or
  about +2 standard deviations above the person's baseline). Stops one extreme day,
  unhealthy extremes or a cheating spike from deciding a pact.
- **Load cap:** if last week's training load is more than ~1.5× the person's average week
  over the last 4 weeks, training above that level earns no points (Gabbett 2016: injury
  risk rises with sudden spikes). Needs ~4 weeks of history; the demo uses simulated history.
  **It never blocks the goal itself (Jay, Dec 5):** the allowed weekly amount is at least
  what the goal asks for, and the cap applies only in raw and improvement ranking (in
  completion, going past the goal already earns nothing). It only stops training beyond
  the goal. Ramping goals up gradually (2 -> 3 -> 4 a week) is a post-hackathon idea.
- **Rest days are excused, not rewarded:** a low-recovery rest day is left out of the target
  ("doesn't count against you") rather than counting as a success, so resting can't win
  a 1st-place reward. Limit: 2 excused days per calendar week.
  - "Low recovery" = SensorBio recovery score ≤ 33/100 (22% of real days in our data) and
    the day's goal was missed.
  - **On by default only for exercise goals** (workouts, active minutes, active and workout
    calories), the same list as the load cap. Off for sleep and steps: SensorBio's
    recovery score is built largely from last night's sleep, so a short night would
    excuse itself. A rule can switch it on explicitly.
- **No medication toggle** in this prototype (decided by Jay, Dec 5).

## Scoring details (Jay, Dec 5)

- **Goal types** the engine handles: more is better (`at_least`), less is better
  (`at_most`), and consistency (`consistent`). Each goal has a daily target and optionally
  "N days a week" (e.g. gym 4×/week: a day qualifies or not).
- **Sleep goals can be about duration or regularity.** Duration ("at least 7.5 h every
  night") uses time actually asleep (light + deep + REM); time in bed is a separate metric.
  Each night belongs to the morning it ends on.
- **Sleep regularity** is measured against the person's own usual bedtime (median of the
  nights before the pact), not a fixed clock time, so a regular night owl isn't penalised.
  Each night scores by how far off usual it was against the rule's allowance (60 min off
  with a 30 min allowance = 50%). "Asleep by 11 pm" is a different goal (less-is-better on bedtime).
- **Completion:** each day earns its share of the target (6 h of 7.5 h = 80%), or 1/0 for
  "N days a week" goals. Total = points ÷ days required, max 100%.
- **Improvement:** each day is scored by how far above the person's normal they were, in
  units of their usual day-to-day variation, capped at +2. Baselines use the median and
  median absolute deviation so one unusual day barely moves them; at least 3 days needed.
- **Missing days** (band not worn) score 0 in completion and raw, and **−1 in improvement**
  (one step below normal), so taking the band off on bad days doesn't pay.
- **Score caps** come in three forms: the rule's optional `cap` on raw values, the +2 limit
  in improvement, and the 100% ceiling in completion.
- **Ties** share a rank; members with no data rank last.

## SensorBio data (Jay, Dec 5)

- A day counts as **worn** only if it has steps, sleep or SensorBio scores. Calories alone
  don't count: SensorBio estimates resting calories even for people who never wore the band.
- A zero where zero is impossible (scores, sleep, a whole day of steps) means "no data" and
  isn't stored. `workouts` is stored (including 0) only on worn days.
- Real data available: 21 of 50 org users, Nov 22 – Dec 5. Too short for the load cap and
  tiers, so the demo adds simulated history (marked `source="simulated"`).
- **Metric catalogue** (`DB/bioprofiles_DB/metrics.py`) is the list rules may use. It follows
  what the API can actually give; names match Bilal's catalogue, with units in the name
  (`sleep_duration_min`, `resting_hr_bpm`, `resting_hrv_ms`). Every metric in Bilal's
  catalogue can be produced.
- **API coverage** (checked against the API spec and all 21 users with data, Dec 5):
  - Workout minutes come from the details inside `/v1/activities` (active time, in seconds).
    Every recorded activity is kept: exercise totals (`workouts`, `workout_minutes`),
    sessions and minutes per type (gym, running, cycling, walking, yoga, pickleball),
    meditation separately (`meditation_sessions`, `meditation_minutes`, not a workout),
    and `spot_checks`.
  - **Rule of thumb (Jay):** store every SensorBio measurement whose unit we know, so any
    goal it can support is possible. Skipped only where the unit is unknown (per-activity
    form, consistency, score, reps, distance, weight, cadence).
  - Step distance arrives in km or miles depending on the user; stored as miles.
  - Sleep also gives average heart rate, SpO2, breathing rate and HRV during sleep (stored, private).
  - Not used: `/v1/timeseries/activity-normalized` (per-minute activity, undocumented scale,
    6-hour windows: 4 extra calls per person per day), `/v1/timeseries/biometrics/cm`
    (empty for everyone; likely needs the SDK's continuous mode), `/v1/insights` (empty).
- **The mobile SDK** (iOS 18+ / Android 10+ native only) streams live heart rate, HRV, raw PPG
  and ECG; the SDK key stays on our server and is exchanged at `POST /sdk/v1/token` for a
  single-use user token. Not needed for the core app; only for a live demo such as the
  bounce-back duel.
- `recovery_score` is private in both catalogues (resolved with Bilal, Dec 5: goal_compiler now reads the `private` flag from this catalogue).

## Goal compiler ↔ scoring engine split (Jay, Dec 5)

Agreed after reviewing Bilal's `bilal/ai-rewards` branch:
- **Rule format: Bilal's** (`goal_compiler/schema.py`: conditions, absolute / % of normal /
  distance from normal, `days_required` per `period_days`). `scoring_engine/rule_adapter.py`
  reads it; nothing else in the scoring engine depends on its shape.
- **The scoring engine owns all scoring** (as on the whiteboard): checking a day, period
  totals, ranking and winners. goal_compiler does not score. Bilal's scoring functions in
  `goal_compiler/rules.py` (`evaluate_day`, `evaluate_period`, `ranking_score`, `places`,
  the logic in `preview`) are replaced by calls to the scoring engine.
- **Interfaces the scoring engine provides to goal_compiler:** `preview(rule, user_id, days)`
  for "test this rule on my past data", plus `get_daily_values`, `get_baselines` and
  `get_low_recovery_dates`. Calls go one way: goal_compiler → scoring_engine. The scoring
  engine reads rules from the database and never calls goal_compiler.
- **Score caps live in the engine**, not the rule (Bilal's format has no cap field):
  `safeguards.SCORE_CAPS` per metric for "at least" goals (e.g. 25,000 steps, 9 h sleep,
  120 workout minutes a day). A cap never sits below the goal's own target.
- **Winners:** coupons and friend rewards get the winner from settlement, which reads
  `PactStanding` (rank 1). They don't compute places themselves.
- **Missing days and rest days follow Jay's decisions** above (missing = 0 / −1 in
  improvement; rest days excused, exercise goals only), not "skipped" / "counts as success".
- **Ranking modes:** completion, improvement and raw. Bilal adds completion on his side.
- **One rules table:** the `GoalRule` model in `DB/goal_DB/`, with Bilal's extra columns added.
- **One metric catalogue:** `DB/bioprofiles_DB/metrics.py`. Rules may use only its names.
- **`recovery_score` is private** (raw value never shown to others; progress and rank are).
- Bilal's shared-file edits (`configs.py` `DB_PATH`, `ARCHITECTURE.md`, `ROLES.md`) are fine;
  review them when his branch merges.

## Goal compiler, coupons and friend rewards: Bilal's side of the split (Bilal, Dec 5)

How `bilal/ai-rewards` was changed to fit the split above:
- **No scoring in goal_compiler.** `goal_compiler/rules.py` is deleted. "Test on my past data"
  (`POST /goals/{id}/preview`) calls `scoring_engine.interface.preview`, for the signed-in user's
  own data only (`X-User-Id`, our `User.id`). The debrief counts days met, streaks and comebacks
  from the scoring engine's day results; a missing day counts as missed, an excused day is left out.
- **Rules are saved in `GoalRule`** with its current columns; no new columns needed. Status and
  category live inside `rule_json`; `measurable` = the rule can be tracked; `rejection_note` = the
  user's reason. Rows whose `rule_json` isn't a valid rule are ignored by goal_compiler.
- **Metrics:** goal_compiler builds on `DB/bioprofiles_DB/metrics.py` and reads `private` from it.
  Goals may use the 16 original metrics plus `awakenings`, `step_active_min`, `workouts`,
  `meditation_sessions`, `meditation_minutes`, and sessions and minutes per exercise type. Safe
  ranges are in `goal_compiler/safety.py` (`LIMITS`). Left out on purpose: calories (no eating or
  weight goals), the private sleep vitals (SpO2, breathing rate, sleep HR and HRV), spot checks.
- **`rest_day_credit` is true only for exercise goals:** `safety.check_rule` sets it from
  `scoring_engine.rule_adapter.TRAINING_METRICS`, so the rule never says something the engine ignores.
- **Ranking modes:** goal_compiler lists completion, improvement and raw (`GET /goals/ranking-modes`,
  for the pact creator), and the debrief takes the pact's mode to say how first place was won.
- **Coupons:** offers are rows in `Coupon` (`goal_tags` = the goal category, or `any`), so
  `Pact.reward_coupon_id` points at them. Two coupon_catalog tables add what `Coupon` lacks:
  `coupon_offer_terms` (discount text, code prefix, quantity left, expiry) and `coupon_issued` (the
  wallet: code, opened, used). `reward_coupon_id` empty = surprise picked to fit the goal;
  `reward_is_surprise` hides a chosen offer until it's opened. Winners = rank 1 in `PactStanding`,
  passed in by settlement; at least 4 days of data to receive one.
- **Friend rewards:** one line of text in `FriendReward`, linked as `Pact.reward_friend_id`, for
  first place. The earlier forfeits and "everyone who beat their normal" rewards were dropped to
  match "rewards go to first place".
- **For the scoring engine (suggestion):** a "% of normal" target needs a floor under the normal,
  or someone whose normal is 0 meets it every day. The old goal_compiler floors are listed in
  `goal_compiler/README.md` ("For Jay").

## Goals relative to a normal (Jay, Dec 5)

- **No usable normal, no relative goal.** A person can't create or join a "% of normal" or
  "within X of usual" pact without a normal (3+ days of data in the last 28), and can't use
  "% of normal" when that normal is 0 (110% of 0 is met by doing nothing). Normals are
  medians, so this also blocks "% of normal" for things done only on some days (e.g. running);
  those goals should use a fixed target or "N days a week". `scoring_engine.interface.
  check_eligibility(rule, user_id)` gives the reasons; pact creation and joining call it.
- **Backstop in scoring:** a "% of normal" day against a normal of 0 scores as missing.

## Fair play (Jay, Dec 5)

- **Three automatic checks** on activity and sleep metrics: impossible values, spikes (2x the
  person's recent best, 3x their normal, 14+ days of history) and shared bands (identical step
  counts on 3+ days). Vitals are never flagged: an odd heart rate is a wellness matter.
  The first spike rule (3x normal, 7 days of history) flagged 4-6 real participants after
  Thanksgiving week; the stricter rule flags none.
- **Removal needs reports from at least half of the other members AND an automatic flag**
  during the pact. Reports alone (ganging up) or flags alone (false alarms) never remove anyone.
- **Reports use fixed reasons**, never free text, so no one types health details into them.
- **Others see only "under review"**; the flagged person sees which metric and day.

## Season replay and demo pacts (Jay, Dec 5)

- **Real participants may appear in demo pacts (Jay).** Everyone in the SensorBio org,
  Jay included, agreed to share their data for the hackathon (SensorBio app consent and
  the hackathon's form), knowing teams would build with it. Their consent records in the
  app are created on that basis, with raw-number sharing off: other members see progress
  and rank, not step counts or hours.
- **Real logins for real participants (Dec 6):** a participant at the hackathon can claim
  their own record with their own email and password (`python -m demo.claim_account`). There
  is no shared password for real people. Claimed people go first into a real-only finished
  pact (real data, real winner), so the demo shows real people and a real result.
- **Names:** replay output and the demo database use "Participant N"; demo people keep
  their demo names. Switching to real names needs everyone's OK to be shown by name.
- **Season replay** (`scoring_engine/replay.py`, `GET /replay`) ranks everyone's real days
  on preset goals under all three modes. Read-only. On Nov 29 - Dec 4, raw steps and
  improvement crown different winners (sleep too). Demo people are left out by default.

## Leagues: promotion and relegation (Jay, Dec 5)

- Data places a person in a fitness tier once (`tiers.compute_tiers`). After that, matched
  fitness pacts move them (`scoring_engine/league.py`), like Duolingo leagues.
- First place (ties included) goes up one tier. Last place goes down one, but only in
  groups of 3+ people with data, so nobody is stuck as the weakest member everywhere.
- Only ended **matched** pacts with a **fitness** goal (steps, activity, workouts) count,
  once they are scored to the last day. Members with no data in the pact don't move.
- Each move is a `TierMove` row (one per person and pact), so a pact never moves anyone
  twice. People with a move are no longer re-placed by data. Runs in every refresh.

## Next step: a better "normal" for some-days activities (Jay, Dec 5)

- A normal is the median day, so for workouts and meditation it is 0 for anyone doing them
  fewer than 4 days a week (real data: 1 of 21 people has a workout normal above 0). For the
  demo, "% of normal" is blocked for these metrics (goal_compiler) and they use fixed
  targets with days per week; check_eligibility still blocks anyone without a usable normal.
- **Next step:** measure these normals as a weekly total, or the median of active days, so
  "% of normal" works for anyone who has done the activity. Then lift the blanket block.

## Open

- Login: our own users table vs "Sign in with SensorBio" (Reyan).
- Moving the database path into `configs.py` (shared file, needs the team's OK).
- Owners for the FastAPI entry point (`main.py`) and any repo-wide `tests/` folder.
