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
- **Rest days are excused, not rewarded:** a low-recovery rest day is left out of the target
  ("doesn't count against you") rather than counting as a success, so resting can't win
  a 1st-place reward. Limit: 2 excused days per calendar week.
  - "Low recovery" = SensorBio recovery score ≤ 33/100 (22% of real days in our data) and
    the day's goal was missed.
  - **On by default only for exercise goals** (workouts, active minutes, active and workout
    calories), the same list as the load cap. Off for sleep and steps: SensorBio's
    recovery score is built largely from last night's sleep, so a short night would
    excuse itself. A rule can switch it on explicitly.
- Not decided / not building unless asked: the medication toggle from the research notes.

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

## Open

- Login: our own users table vs "Sign in with SensorBio" (Reyan).
- Moving the database path into `configs.py` (shared file, needs the team's OK).
- Owners for the FastAPI entry point (`main.py`) and any repo-wide `tests/` folder.
