# /goal_compiler

**Owner:** Bilal (Person 2: AI + rewards)

Turns a goal in plain words ("go to bed at the same time") into a **rule**: which
SensorBio metrics to check each day, what counts as a successful day, and how many
successful days a pact needs. Also writes the end-of-pact **debrief**.

## Files

| File | What it does |
|---|---|
| `schema.py` | **The contracts.** `Rule` (the rule format) and the debrief input/output. Tell Jay and Reyan before changing it |
| `rules.py` | What a rule means: `evaluate_day`, `evaluate_period`, `preview`, and ranking a pact (`ranking_score`, `places`). Pure functions |
| `catalogue.py` | Loads the metric catalogue (Jay's `DB/metric_catalogue.json`, or the sample until it exists) |
| `safety.py` | Safe ranges per metric, checked in code after every compile; refuses clearly harmful goals before any AI call |
| `service.py` | The pipeline: precheck → saved rule → similar saved rule → (research) → compile → safety check → save |
| `debrief.py` | End-of-pact debrief: AI writes words around computed numbers, a check rejects invented numbers, template fallback |
| `store.py` | The only code that touches goal_DB (saved rules, `user_approved` flag, rejection feedback) |
| `routes.py` | HTTP endpoints (below) |
| `cli.py` | Try it from the terminal |
| `agent/llm.py` | The only code that calls the Claude API |
| `agent/prompts.py` | Prompts |
| `agent/seed_rules.json` | 9 pre-approved rules for common goals (no AI call needed for these). Thresholds checked against real participant data |
| `agent/sample_metric_catalogue.json` | 16 metrics from the SensorBio API spec, checked against the real export. Each entry names its REST field **and** its export column. Used until Jay's exists |

## The rule format

```json
{
  "status": "ok",
  "category": "movement",
  "title": "Beat your normal steps",
  "summary": "You walk at least 10% more steps than your normal, and low-recovery rest days count.",
  "conditions": [
    {"metric": "steps", "comparator": "at_least", "target_kind": "percent_of_baseline", "target": 110}
  ],
  "days_required": 5,
  "period_days": 7,
  "rest_day_credit": true,
  "user_message": ""
}
```

- `status`: `ok`, `unsafe_softened` (made safer; `user_message` says how), `not_measurable` or `unsafe_refused` (no conditions; `user_message` explains). Only `ok` and `unsafe_softened` rules can become pacts.
- `category`: `sleep`, `movement`, `recovery` or `stress`. Use it for matchmaking and for picking sponsor rewards.
- How a condition is checked:

| `target_kind` | `comparator` | the day succeeds when |
|---|---|---|
| `absolute` | `at_least` / `at_most` | value ≥ / ≤ target |
| `percent_of_baseline` | `at_least` / `at_most` | value ≥ / ≤ the person's normal × target / 100 |
| `distance_from_baseline` | `within` | \|value − normal\| ≤ target |

A day succeeds when every condition succeeds. A day with a missing metric is **skipped**, never counted as a fail. With `rest_day_credit`, a missed day (with data) counts as a rest day when recovery was low.

## For Jay (scoring_engine, DB)

**What goal_compiler uses from you:**

1. **`DB/metric_catalogue.json`**, in the same format as `agent/sample_metric_catalogue.json`. Every metric is **one number per person per day**. Units:
   - Bedtime and sleep midpoint: minutes after 12:00 noon (22:30 = 630).
   - Wake time: minutes after midnight (07:15 = 435).

   When you add a metric, tell Bilal so `safety.LIMITS` gets its safe ranges; until then, rules can't use it.
2. **`scoring_engine.get_daily_values(user_id: str, days: int) -> list[dict]`**: the last `days` days, oldest first, each `{"date": "YYYY-MM-DD", "<metric id>": number or None, ...}`.
3. **`scoring_engine.get_baselines(user_id: str) -> dict`**: `{"<metric id>": the person's normal}`.
4. *(Optional)* **`scoring_engine.get_low_recovery_dates(user_id: str, days: int) -> list[str]`**: dates with low recovery, used for rest-day credit.

Items 2–4 power "test this rule on my past data" (`POST /goals/{id}/preview`). Until they exist, that endpoint answers 503 with a clear message.

**What you call:**
- To score a pact, use `goal_compiler.rules.evaluate_day(rule, day, baseline, recovery_low)` for each day and `evaluate_period(rule, days)` for the period. Then scoring and "test on my past data" always agree.
- Load a pact's rule with `goal_compiler.service.get_rule(rule_id)`.

**Ranking (Jay's decision: the pact creator picks the mode):**
- `rules.ranking_score(rule, day_results, mode)` gives one number per member; higher is better.
  - `"improvement"`: share of the goal completed against *their own* normal, with the average day score as a tie-breaker. A beginner can beat an athlete.
  - `"raw"`: average raw value of the rule's first metric. `at_least`: higher wins; `at_most`: lower wins; `within`: closest to their normal wins.
- `rules.places(scores)` gives `{member: 1, 2, 2, 4}`. Ties share a place, and members with no data get `None`.
- Use these for leaderboards so the leaderboard, coupons and friend rewards always agree on who won.

**From the real-data check (2026-12-05):**
- **Base each person's normal on as much history as possible.** Nov 24–30 was Thanksgiving week: median steps were ~4k vs ~11k after, so nearly everyone "beat their normal" the next week.
- **HRV and recovery swing a lot night to night**, so "at or above your normal" passes about half the time by chance (45% in the data). Consider scoring those metrics on the pact's average rather than day by day.

## For Reyan (app, pact_services)

**Endpoints** (mount with `app.include_router(goal_compiler.routes.router)`):

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/goals/metrics` | | catalogue entries (`id`, `label`, `unit`, `category`, `shareable`, …) |
| POST | `/goals/compile` | `{"goal_text": "...", "research": false}` | `CompileResult` (below). 422 for empty/too long, 503 if the AI is unavailable |
| GET | `/goals?approved_only=true` | | saved rules (pick-from-a-list screen) |
| GET | `/goals/{rule_id}` | | one `CompileResult` |
| POST | `/goals/{rule_id}/approve` | | user said "looks right" |
| POST | `/goals/{rule_id}/reject` | `{"reason": "..."}` | user said "this isn't my goal"; the reason guides the next compile |
| POST | `/goals/{rule_id}/preview` | `{"user_id": "...", "days": 14}` | per-day results + summary ("test on my past data") |
| POST | `/goals/debrief` | `DebriefFacts` | `{"debrief": DebriefText, "source": "ai" \| "template"}` |

Debrief facts now also take `place` and `group_size` (`facts_for_member(..., place=place[m], group_size=len(members))`). Only first place is passed to the AI (`won`), so lower placings are never mentioned.

`CompileResult` = `{"rule_id", "goal_text", "rule": Rule, "source": "saved" | "saved_match" | "compiled" | "precheck", "user_approved": true | false | null, "issues": [...]}`

Suggested screen flow:
1. Type a goal.
2. `POST /goals/compile`.
3. If `rule.status` is `not_measurable` or `unsafe_refused`, show `rule.user_message`.
4. Otherwise show `rule.title` and `rule.summary` with a "Test on my past data" button (`/preview`).
5. Approve or reject.
6. Create the pact with `rule_id`.

**pact_services.creation:** load the rule with `goal_compiler.service.get_rule(rule_id)`. Only create pacts from rules whose `trackable` is true.

**pact_services.settlement:** for each member, at the end of a pact:
```python
from goal_compiler import debrief, rules
period = rules.evaluate_period(rule, day_results)   # day_results from scoring_engine
facts = debrief.facts_for_member(rule, period, metric_changes, pact_title, team_result, rest_days)
text, source = debrief.write_debrief(facts)          # never fails: falls back to a template
```
`metric_changes` = `[debrief.metric_change(label, unit, normal, average), ...]`, using **only that member's own** numbers.

**Privacy for the app:** metrics with `shareable: false` (resting HR, HRV) must never be shown to other people.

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
python -m pytest goal_compiler -q
```
They use a fake Claude agent and an in-memory database: no network, no cost.
