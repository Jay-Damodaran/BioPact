# /login_consent

**Owner:** Reyan (Person 3: app + social)

**Login decision (hackathon):** our own users table, no "Sign in with SensorBio" yet.
- Demo (`DEMO_MODE=true`): people pick themselves from the users data_sync created.
- Anyone can sign up with a display name (no SensorBio data until linked).
- Sessions: random token in an HttpOnly cookie, kept in memory (a restart logs everyone out).

Writes `User` and `Consent`. `service.has_consented(session, user_id)` is checked before
anyone joins a pact or the match queue. Bump `service.TERMS_VERSION` when `TERMS` changes,
and everyone is asked again.

`db.py` holds the one engine Reyan's modules use (tests swap in `:memory:`).

| Method | Path | |
|---|---|---|
| POST | `/auth/signup` | `{display_name}` |
| GET | `/auth/demo-users` · POST `/auth/demo-login` | demo only |
| GET | `/auth/me` · `/auth/terms` | |
| POST | `/auth/consent` | `{share_progress, share_raw_values}` |
| POST | `/auth/logout` | |

Other routers get the user with `Depends(login_consent.routes.current_user)` (an int).
main.py overrides Bilal's `current_user` (string IDs) with this.
