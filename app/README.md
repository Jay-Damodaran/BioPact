# /app

**Owner:** Reyan (Person 3: app + social)

Web app in plain HTML + JavaScript (no framework, no build step, no CDN), served by
main.py at `/`. Mobile first. Swift later, against the same API.

Screens: login (demo picker or sign up) → consent → my pacts → new pact (goal → check
the rule → set up: solo / friends / match me, ranking, length, reward) → pact page
(leaderboard, invite codes, cheers, leave) → join with a code → rewards wallet.

- `js/api.js`: fetch wrapper. Until Bilal's goal and coupon endpoints are merged, it
  uses sample responses for them and the screens show a "Sample data" label.
- `js/main.js`: hash router and every screen. Live cheers arrive as toasts.
- Privacy: shows places and points only, never other members' raw health values.

Run: `DEMO_MODE=true .venv/bin/uvicorn main:app --reload`, open http://127.0.0.1:8000

## Fair play and sync (Jay's endpoints)

- **Report** link on other members' rows: reasons from `GET /fair-play/reasons`, sent with
  `POST /fair-play/reports`. The reporter only ever sees "Report received".
- **Under review** badge from `GET /fair-play/pacts/{id}`. The signed-in person alone also
  sees a gentle note when their own data looked unusual (metric and day, no values).
- **Sync my wristband** on the home screen: `POST /api/sync`, then polls `GET /api/sync`.
