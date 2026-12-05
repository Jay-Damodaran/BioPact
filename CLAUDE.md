# BioPact: rules for coding agents

BioPact is a 48-hour hackathon project (SensorBio x Silicon Hills "Hack the Waveform",
submissions due Sunday Dec 6, 4:00 PM). People form health-goal "pacts" with friends
or matched strangers, scored from SensorBio wristband data against each person's own
baseline. Read `ARCHITECTURE.md` (call graph, data flow, who writes which store) and
`ROLES.md` (who owns which folder) before changing anything.

## Folder ownership

Only edit the folders your person owns (see `ROLES.md`). If a change is needed in
another person's folder or a shared file, stop and say so instead of editing it.

- Jay: `DB/`, `data_sync/`, `scoring_engine/`, `fair_play/`
- Bilal: `goal_compiler/`, `coupon_catalog/`, `user_defined_rewards/`
- Reyan: `app/`, `pact_services/`, `messaging/`, `login_consent/`
- Shared (ask first): `configs.py`, `requirements.txt`, `.env.example`, `.gitignore`, `ARCHITECTURE.md`, `ROLES.md`, `CLAUDE.md`

## Stack

- Backend: Python 3.11+, FastAPI, SQLite (via SQLModel), pandas for scoring.
- Frontend: plain HTML + JavaScript in `app/`, no framework, no build step. Use
  `fetch()` for the API and `EventSource` for live updates. FastAPI serves the files.
- AI: the Anthropic Python SDK, called directly. No agent frameworks.
- SensorBio REST API: `https://api.sensorbio.com`, HTTP/2 only (`httpx` with
  `http2=True`), header `Authorization: APIKey <org key>`. No webhooks: poll.

## Rules

- Do not add any dependency (Python or JavaScript) without Jay's OK. Never add
  telemetry, analytics or crash-reporting libraries, and never load scripts from a CDN.
  See "Security and privacy" in `ROLES.md`.
- Health data never goes into logs, URLs, error messages or notification text.
- Read settings and secrets only through `configs.py`. Never call `os.environ` elsewhere.
- Never commit `.env`, API keys, or database files. Never send keys to the browser.
- Arrows point one way (see `ARCHITECTURE.md`): a module never calls back up into a
  module that calls it.
- Each data store has one writing module. Only `pact_services/store.py` writes pacts_DB.
- Cheers in `messaging/` are delivered once and never stored.
- Wellness wording only. Never diagnose, never show one person's raw HRV or stress
  to another person.
- Work on your person's branch; merge to `main` through a pull request.
- Run `pytest` before pushing.
