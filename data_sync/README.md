# /data_sync

**Owner:** Jay (Person 1: data + scoring)

Pulls SensorBio data for every org user into `DailyMetric` (bioprofiles). REST API,
org key, HTTP/2 only, requests paced 0.4 s apart. No webhooks, so it runs on demand.

```bash
python -m data_sync                      # new days, plus the last 2 again
python -m data_sync --days 21            # how far back for users seen for the first time
python -m data_sync --refetch-days 14    # backfill: fetch the last 14 days again for everyone
python -m data_sync.seed                 # demo: 42 days of simulated history for 6 demo people
python -m data_sync.seed --clear         # delete every simulated row (real data untouched)
```

**Keeping data and leaderboards fresh while the app runs** (`refresh.py`): one pass syncs
SensorBio, scores pacts up to yesterday and recomputes tiers. Without an API key the sync is
skipped and scoring still runs. Start it from `main.py`'s lifespan with one line:

```python
from data_sync.refresh import start_background_refresh
stop = start_background_refresh()   # now, then every 15 min; stop.set() at shutdown
```

`POST /api/sync` ("Sync now") runs the same refresh in the background.

In the FastAPI app: `app.include_router(data_sync.routes.router)` gives
`POST /api/sync` (start in the background) and `GET /api/sync` (status and counts).

| File | Job |
|---|---|
| `client.py` | HTTP client: auth, pacing, retries, pagination. Errors name endpoint and status only |
| `extract.py` | The only code that knows SensorBio's response shapes. Payload → `{metric: value}` |
| `store.py` | Writes `DailyMetric` (upsert) and creates `User` rows for org members |
| `sync.py` | Orchestration: which days to fetch per user, skipping users with no data |
| `refresh.py` | The timer / "Sync now" trigger: sync, then `scoring_engine` scoring and tiers |
| `routes.py` | `POST /api/sync`, `GET /api/sync` |
| `seed.py` | Simulated history for 6 demo people (`source="simulated"`) |

Behaviour:
- **Incremental.** Fetches days after the user's last synced day, plus the last 2 days again (SensorBio may still be processing them).
- **Users with no data** in their newest 3 days are skipped on first sync.
- **Missing vs zero.** A zero where zero is impossible (scores, sleep, a whole day of steps) is treated as "no data" and not stored. `workouts` is stored (including 0) only on days with other data, so it means "wore the band, logged N workouts".
- **Sleep** belongs to the morning it ends on, using the longest session that night.
- **Workouts**: count and active minutes per day from activity details. Spot checks and meditation excluded.
- **Step distance** is converted to miles (SensorBio sends km or miles depending on the user).
- Endpoints used: `/v1/organizations/users[/ids]`, `/v1/scores`, `/v1/sleep`, `/v1/step/details`, `/v1/calorie/details`, `/v1/activities`.

Metric names and units: `DB/bioprofiles_DB/metrics.py` (`CATALOGUE`). Goal rules should only use those names.

Privacy: only ID, name and SensorBio ID are stored per user (never email, birthday,
height or weight). No health values or SensorBio IDs in logs or error messages.

Rules for this folder: see `ROLES.md` and `CLAUDE.md` at the repo root.
