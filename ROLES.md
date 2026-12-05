# Roles

Three owners, each in their own folders. Each person (and their agents) edits only
their own folders. To change something in someone else's folder, or in a shared
file, message its owner first.

| | **Jay: Person 1, data + scoring** | **Bilal: Person 2, AI + rewards** | **Reyan: Person 3, app + social** |
|---|---|---|---|
| Owns folders | `DB/` (incl. `goal_DB/`, `bioprofiles_DB/`), `data_sync/`, `scoring_engine/`, `fair_play/` | `goal_compiler/` (incl. `agent/`), `coupon_catalog/`, `user_defined_rewards/` | `app/`, `pact_services/`, `messaging/`, `login_consent/` |
| Builds | SensorBio sync, all database tables, metric catalogue, baselines, daily scores, tiers, leaderboards, fair-play flags, season replay data, frozen seed data | Goal → rule JSON with the Claude API, safety limits per metric, saved-rule lookup, end-of-pact AI debrief, sponsor offers, reward rules, coupon wallet, friend-defined rewards | HTML + JavaScript web app (all screens), pact endpoints (join, invite, solo, matchmaking, lifecycle, settlement), cheers, login and consent screens |
| Works against | Real SensorBio data | A sample metric catalogue and sample day data | Fake API responses until the real endpoints exist |
| Sunday | Freeze the seed data | Pre-generate the demo debrief and rewards | Pitch, slides, backup video |

## Hand-offs between people

These are the points where one person's code calls another's. Agree on the format
before building, and write it down in the owning folder's README.

| From | To | What |
|---|---|---|
| Bilal `goal_compiler` | Jay `scoring_engine`, Reyan `pact_services.creation` | The rule JSON format (Bilal owns it) |
| Jay `scoring_engine` | Reyan `pact_services` (membership, matchmaking, settlement) | Baselines, tiers and daily scores, read from the database (Jay owns them) |
| Jay `DB` | Everyone | Table models (Jay owns them) |
| Bilal `coupon_catalog`, `user_defined_rewards` | Reyan `pact_services.settlement` | Offers and friend rewards |
| Reyan `pact_services.membership` | Jay `fair_play`, Reyan `messaging` | Who is in which pact; flag or remove a member |
| Reyan `login_consent` | Reyan `pact_services.membership` | Consent check before anyone joins |

## Shared files (message the team before changing)

`configs.py`, `requirements.txt`, `.env.example`, `.gitignore`, `ARCHITECTURE.md`, `ROLES.md`, `CLAUDE.md`

## Not assigned yet

- Live "bounce-back duel" (phone app with the SensorBio SDK). Optional; decide Saturday evening. Needs a Mac with Xcode and a real iPhone.
- Demo controls (skip to the end of a pact, force fallbacks): whoever finishes first.
