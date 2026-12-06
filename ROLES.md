# Roles

Three owners, each in their own folders. Each person (and their agents) edits only
their own folders. To change something in someone else's folder, or in a shared
file, message its owner first.

| | **Jay: Person 1, data + scoring + security/privacy** | **Bilal: Person 2, AI + rewards** | **Reyan: Person 3, app + social** |
|---|---|---|---|
| Owns folders | `DB/` (incl. `goal_DB/`, `bioprofiles_DB/`), `data_sync/`, `scoring_engine/`, `fair_play/` | `goal_compiler/` (incl. `agent/`), `coupon_catalog/`, `user_defined_rewards/` | `app/`, `pact_services/`, `messaging/`, `login_consent/` |
| Builds | SensorBio sync, all database tables, metric catalogue, baselines, daily scores, tiers, leaderboards, fair-play flags, season replay data, frozen seed data. **Security and privacy review of the whole repo** (see below) | Goal → rule JSON with the Claude API, safety limits per metric, saved-rule lookup, end-of-pact AI debrief, sponsor offers, reward rules, coupon wallet, friend-defined rewards | HTML + JavaScript web app (all screens), pact endpoints (join, invite, solo, matchmaking, lifecycle, settlement), cheers, login and consent screens |
| Works against | Real SensorBio data | A sample metric catalogue and sample day data | Fake API responses until the real endpoints exist |
| Sunday | Freeze the seed data | Pre-generate the demo debrief and rewards | Pitch, slides, backup video |

## Hand-offs between people

These are the points where one person's code calls another's. Agree on the format
before building, and write it down in the owning folder's README.

| From | To | What |
|---|---|---|
| Bilal `goal_compiler` | Jay `scoring_engine`, Reyan `pact_services.creation` | The rule format (`goal_compiler/schema.py`, Bilal owns it), `service.get_rule(rule_id)`, and what a rule means: `rules.evaluate_day` / `evaluate_period` (Jay scores with these, so scores and "test on my past data" always agree). Details: `goal_compiler/README.md` |
| Jay `DB`, `scoring_engine` | Bilal `goal_compiler` | `DB/metric_catalogue.json` (same format as `goal_compiler/agent/sample_metric_catalogue.json`), `scoring_engine.get_daily_values(user_id, days)`, `get_baselines(user_id)`, optional `get_low_recovery_dates(user_id, days)` |
| Jay `scoring_engine` | Reyan `pact_services` (membership, matchmaking, settlement) | Baselines, tiers and daily scores, read from the database (Jay owns them) |
| Jay `DB` | Everyone | Table models (Jay owns them) |
| Bilal `goal_compiler`, `coupon_catalog`, `user_defined_rewards` | Reyan `pact_services` (creation, settlement) | Ranking: `rules.ranking_score(rule, days, mode)` + `rules.places(scores)` (mode = the creator's "improvement" or "raw"). Creation: `coupon_catalog.service.check_offer_choice(offer_id)` when the creator picks a reward. Settlement: `coupon_catalog.service.issue_rewards(PactOutcome)` (first place), `user_defined_rewards.service.resolve(pact_id, [MemberStanding])`, `debrief.facts_for_member` + `write_debrief` |
| Reyan `pact_services.membership` | Bilal `user_defined_rewards` | `is_member(pact_id, user_id) -> bool` |
| Reyan `pact_services.membership` | Jay `fair_play`, Reyan `messaging` | Who is in which pact; flag or remove a member |
| Reyan `login_consent` | Reyan `pact_services.membership` | Consent check before anyone joins |

## Security and privacy (Jay)

Goal: nothing in our code or our dependencies leaks user data. Jay reviews; everyone
follows the rules. Any new dependency (Python or JavaScript) needs Jay's OK first.

**Dependencies**
- No libraries that send telemetry, analytics or crash reports. No Sentry, PostHog,
  Segment, Mixpanel, Google Analytics, Firebase Analytics or similar, in Python or in `app/`.
- Check every package in `requirements.txt` and anything added later: what does it
  send over the network, and to whom? Note the result next to it in `requirements.txt`.
  - Known: the Anthropic SDK sends platform headers (OS, Python version, SDK version)
    with each Claude API request. That is request metadata to an API we call on
    purpose, not tracking, but it should be on the list.
- Run `pip-audit` for known vulnerabilities, and pin exact versions before the demo
  (`pip freeze > requirements.lock`).
- No JavaScript from CDNs in `app/`: download libraries (e.g. Chart.js) into
  `app/js/vendor/` so a user's browser never contacts a third party.

**Our own code**
- Health data never goes into logs, URLs or query strings, error messages, or
  notification text.
- Keys stay on the server (`configs.py` + `.env`); nothing secret in `app/`.
- Send the Claude API only what a call needs: numbers and goal text, never names,
  emails or SensorBio IDs.
- Cheers are never stored; database files and `.env` are never committed.
- Before each merge to `main`, check the diff for keys and personal data
  (or run a scanner such as gitleaks).
- With Reyan: consent screens, HRV and stress private by default, leaderboards show
  progress against each person's own baseline, never raw values.

## Shared files (message the team before changing)

`configs.py`, `requirements.txt`, `.env.example`, `.gitignore`, `ARCHITECTURE.md`, `ROLES.md`, `CLAUDE.md`

## Not assigned yet

- Live "bounce-back duel" (phone app with the SensorBio SDK). Optional; decide Saturday evening. Needs a Mac with Xcode and a real iPhone.
- Demo controls (skip to the end of a pact, force fallbacks): whoever finishes first.
