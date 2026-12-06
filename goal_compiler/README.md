# /goal_compiler

**Owner:** Bilal (Person 2: AI + rewards)

Turns a goal in plain words ("go to bed at the same time") into a **rule**: which
SensorBio metrics to check each day, what counts as a successful day, and how many
successful days a pact needs. Also writes the end-of-pact **debrief**.

## Files

| File | What it does |
|---|---|
| `schema.py` | **The contracts.** `Rule` (the rule format), the three ranking modes, and the debrief input/output. Tell Jay and Reyan before changing it |
| `catalogue.py` | The metrics a goal may use: picked from Jay's catalogue (`DB/bioprofiles_DB/metrics.py`), plus a label, category and direction for each |
| `safety.py` | Safe ranges per metric, checked in code after every compile; refuses clearly harmful goals before any AI call |
| `service.py` | The pipeline: precheck → saved rule → similar saved rule → (research) → compile → safety check → save |
| `debrief.py` | End-of-pact debrief: AI writes words around computed numbers, a check rejects invented numbers, template fallback |
| `store.py` | The only code that writes Jay's `GoalRule` table (saved rules, `user_approved`, rejection notes) |
| `routes.py` | HTTP endpoints (below) |
| `cli.py` | Try it from the terminal |
| `agent/llm.py` | The only code that calls the Claude API |
| `agent/prompts.py` | Prompts |
| `agent/seed_rules.json` | 11 pre-approved rules for common goals (no AI call needed for these). Thresholds checked against real participant data |

**No scoring here.** Checking days, totals, ranking and winners all live in Jay's
`scoring_engine` (team decision, `DECISIONS.md`). This module writes rules; the scoring
engine reads them through `scoring_engine/rule_adapter.py`.

## The rule format

```json
{
  "status": "ok",
  "category": "movement",
  "title": "Three runs a week",
  "summary": "You record at least one run, and low-recovery rest days are excused.",
  "conditions": [
    {"metric": "running_sessions", "comparator": "at_least", "target_kind": "absolute", "target": 1}
  ],
  "days_required": 3,
  "period_days": 7,
  "rest_day_credit": true,
  "user_message": ""
}
```

- `status`: `ok`, `unsafe_softened` (made safer; `user_message` says how), `not_measurable` or `unsafe_refused` (no conditions; `user_message` explains). Only `ok` and `unsafe_softened` rules can become pacts.
- `category`: `sleep`, `movement`, `recovery` or `stress`. Used for matchmaking and for picking sponsor rewards.
- What a condition means (the scoring engine checks it):

| `target_kind` | `comparator` | the day succeeds when |
|---|---|---|
| `absolute` | `at_least` / `at_most` | value ≥ / ≤ target |
| `percent_of_baseline` | `at_least` / `at_most` | value ≥ / ≤ the person's normal × target / 100 |
| `distance_from_baseline` | `within` | \|value − normal\| ≤ target |

A day succeeds when every condition succeeds. The first condition is the primary metric (improvement and raw ranking use it). Team decisions on scoring (`DECISIONS.md`):
- A day without data counts as **missed** (0, or −1 in improvement mode).
- `rest_day_credit` is **true only for exercise goals** (workouts, workout or active minutes, sessions of an exercise type). A low-recovery day when the goal was missed is then **excused**: left out of the target, never counted as a success. `safety.check_rule` sets the flag this way whatever the AI wrote.
- **Ranking modes:** `completion`, `improvement`, `raw`. The pact creator picks one (`Pact.ranking_mode`); `GET /goals/ranking-modes` gives the labels for that screen.

## For Jay (scoring_engine, DB)

**What goal_compiler uses from you:**
- `DB/bioprofiles_DB/metrics.py`: the metric names, units, descriptions and `private` flags. `catalogue.GOAL_METRICS` lists the ones goals may use (all have safe ranges in `safety.LIMITS`). Calories and the private sleep vitals (SpO2, breathing rate, sleep HR and HRV) are left out on purpose.
- `DB/goal_DB/models.py` `GoalRule`: rules are saved there, with no extra columns needed (status and category are inside `rule_json`; `rejection_note` holds the user's reason).
- `scoring_engine.interface.preview(rule_json, user_id, days, mode, engine=...)` for "test on my past data".
- `scoring_engine.rule_adapter.TRAINING_METRICS`: which goals are exercise goals (rest days excused).

**What you call:** nothing. The scoring engine reads `GoalRule.rule_json` itself.

**From the real-data check (2026-12-05):**
- **Base each person's normal on as much history as possible.** Nov 24–30 was Thanksgiving week: median steps were ~4k vs ~11k after, so nearly everyone "beat their normal" the next week.
- **HRV and recovery swing a lot night to night**, so "at or above your normal" passes about half the time by chance (45% in the data).
- **A normal of zero makes "% of normal" goals free.** 110% of 0 workout minutes is 0, so every day is met. My old code had a floor per metric (`steps` 2000, `workout_minutes` 10, `sleep_duration_min` 300, `deep_sleep_min` 20, `rem_sleep_min` 30, `sleep_efficiency_pct` 50, `sleep_latency_min` 5, `awake_time_min` 5, scores 20, `resting_hr_bpm` 40, `resting_hrv_ms` 10). Worth adding to `daily.target_value`.

## For Reyan (app, pact_services)

**Endpoints** (mount with `app.include_router(goal_compiler.routes.router)`; the user is the `X-User-Id` header, our `User.id`, until login exists):

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/goals/metrics` | | the metrics a goal can use (`id`, `label`, `unit`, `category`, `shareable`, …) |
| GET | `/goals/ranking-modes` | | `completion`, `improvement`, `raw` with a label and description each (pact creation screen) |
| POST | `/goals/compile` | `{"goal_text": "...", "research": false}` | `CompileResult` (below). 422 for empty/too long, 503 if the AI is unavailable |
| GET | `/goals?approved_only=true` | | saved rules (pick-from-a-list screen) |
| GET | `/goals/{rule_id}` | | one `CompileResult` |
| POST | `/goals/{rule_id}/approve` | | user said "looks right" |
| POST | `/goals/{rule_id}/reject` | `{"reason": "..."}` | user said "this isn't my goal"; the reason guides the next compile |
| POST | `/goals/{rule_id}/preview` | `{"days": 14, "mode": null}` | the scoring engine's preview of the **signed-in user's own** past days: `{"mode", "days": [...], "summary": {...}}`. 401 without a user |
| POST | `/goals/debrief` | `DebriefFacts` | `{"debrief": DebriefText, "source": "ai" \| "template"}` |

`CompileResult` = `{"rule_id", "goal_text", "rule": Rule, "source": "saved" | "saved_match" | "compiled" | "precheck", "user_approved": true | false | null, "issues": [...]}`. `rule_id` is the `GoalRule.id` to store as `Pact.goal_rule_id`.

Suggested screen flow:
1. Type a goal.
2. `POST /goals/compile`.
3. If `rule.status` is `not_measurable` or `unsafe_refused`, show `rule.user_message`.
4. Otherwise show `rule.title` and `rule.summary` with a "Test on my past data" button (`/preview`).
5. Approve or reject.
6. Create the pact with `goal_rule_id = rule_id`, the creator's `ranking_mode`, and the reward (see `coupon_catalog` and `user_defined_rewards`).

**pact_services.creation:** load the rule with `goal_compiler.service.get_rule(rule_id)`. Only create pacts from rules whose `trackable` is true.

**pact_services.settlement:** for each member, at the end of a pact:
```python
from goal_compiler import debrief
from scoring_engine.run import score_pact

results = {r.user_id: r for r in score_pact(engine, pact.id)}     # or your own read of the scores
facts = debrief.facts_for_member(
    rule, results[member].days, metric_changes, pact_title,
    team_result="solo" | "team_won" | "team_missed",
    ranking_mode=pact.ranking_mode or "completion",
    won=(standing.rank == 1), group_size=len(members))             # rank from PactStanding
text, source = debrief.write_debrief(facts)                        # never fails: falls back to a template
```
`days` can be the scoring engine's `DayResult` objects or dicts with `met`, `excused` and `raw_value` (or `value`).
`metric_changes` = `[debrief.metric_change(label, unit, normal, average), ...]`, using **only that member's own** numbers.
Only first place is passed to the AI (`won`), so lower placings are never mentioned.

**Privacy for the app:** metrics with `shareable: false` (resting HR, HRV, recovery score) must never be shown raw to other people.

## Startup

Call `goal_compiler.service.seed_saved_rules()` once when the app starts (safe to repeat).

## Try it

```bash
python -m goal_compiler.cli --seed
python -m goal_compiler.cli "I want to go to bed at the same time every night"   # saved rule, free
python -m goal_compiler.cli "stop scrolling in bed"                              # compiled: one or two API calls
```

## Claude API use

- **Models** (`configs.py`): `CLAUDE_MODEL` (default `claude-opus-5-5`) compiles rules and writes debriefs. `CLAUDE_FAST_MODEL` (default `claude-haiku-5-5`) only checks whether a new goal matches a saved one.
- **Cost** (measured 2026-12-05 against the real API): a new goal costs about $0.02–0.03 (one Haiku check plus one compile). Research adds about $0.11–0.13, because search results are long, so it stays off unless the user asks for it. A debrief costs about $0.008. Saved goals and harmful goals cost nothing.
- **Calls on `CLAUDE_MODEL`** use server-side fallbacks (`server-side-fallback-2026-07-01`, `fallbacks: "default"`): if the model declines, Anthropic's recommended fallback model answers instead.
- **Privacy:** prompts carry only the goal text, the catalogue and computed numbers. Never names, emails or SensorBio IDs.

## Tests

```bash
python -m pytest goal_compiler -q   # Python 3.10+ (Jay's code needs it)
```
They use a fake Claude agent and an in-memory database: no network, no cost.
