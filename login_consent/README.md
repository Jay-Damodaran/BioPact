# /login_consent

**Owner:** Reyan (Person 3: app + social)

**Login decision (hackathon):** our own accounts, no "Sign in with SensorBio" yet.
- Sign up with a display name, email and password; log in with email and password.
- Passwords are hashed with the standard library's scrypt (`passwords.py`), never stored.
  One message for every wrong email/password combination; 5 wrong tries lock that email
  for 15 minutes.
- Demo (`DEMO_MODE=true`): the demo people from `data_sync.seed` get accounts
  `<name>@demo.biopact` with password `biopact-demo` (`service.ensure_demo_accounts`,
  run at startup). Real participants get no account this way. The login screen lists them.
- Sessions: random token in an HttpOnly cookie, kept in memory (a restart logs everyone out).

Writes `User`, `Consent` and `Credential` (email + password hash; the table lives in
`login_consent/models.py`, so login needed no change to `DB/`). `service.has_consented(session, user_id)` is checked before
anyone joins a pact or the match queue. Bump `service.TERMS_VERSION` when `TERMS` changes,
and everyone is asked again.

`db.py` holds the one engine Reyan's modules use (tests swap in `:memory:`).

| Method | Path | |
|---|---|---|
| POST | `/auth/signup` | `{display_name, email, password}` |
| POST | `/auth/login` | `{email, password}` |
| GET | `/auth/demo-accounts` | demo only: demo emails and password |
| GET | `/auth/me` · `/auth/terms` | |
| POST | `/auth/consent` | `{share_progress, share_raw_values}` |
| POST | `/auth/logout` | |

Other routers get the user with `Depends(login_consent.routes.current_user)` (an int).
main.py overrides Bilal's `current_user` (string IDs) with this.
