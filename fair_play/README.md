# /fair_play

**Owner:** Jay (Person 1: data + scoring)

Automatic flags for unusual data, member reports, and removal of a cheating member from a
pact. Reads `DailyMetric`; writes `Report` and `Flag` only; removes members only through
`pact_services.membership.remove`. Never stores health values: a flag names the metric,
day and kind; a report has a fixed reason code.

```bash
python -m fair_play                    # check the last 14 days (also runs in data_sync.refresh)
```

| File | Job |
|---|---|
| `detectors.py` | The three checks (pure functions) |
| `service.py` | `detect`, `report` + the removal rule, `pact_status` |
| `store.py` | All reads and writes |
| `routes.py` | HTTP endpoints |

**Checks** (activity and sleep metrics only; heart rate, HRV, recovery and other vitals are
never flagged, so nothing reads like a diagnosis):
- `impossible_value`: beyond what a person can do in a day (e.g. 60,000 steps, 16 h of sleep).
- `spike`: at least 2x the person's best day of the last 28, 3x their normal and 6 robust SDs
  above it, with 14+ days of history. Tuned on the real data: 0 flags for the participants.
- `shared_device`: two people with identical step counts (1,000+) on 3 or more of the same days.

**Removal needs both** (never one alone): reports from at least half of the other active
members (at least one), and an unresolved automatic flag on one of the pact's days.

**What people see:** other members see only `under_review`; the flagged person also sees the
metric, day and kind. A reporter is told the report was received, not the outcome.

**Endpoints** (user = `X-User-Id` until `main.py` overrides `current_user` with login):

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/fair-play/reasons` | | `{code: label}` for the report form |
| POST | `/fair-play/reports` | `{"pact_id", "reported_user_id", "reason"}` | `{"report_id", "received": true}`; 422 with a message to show |
| GET | `/fair-play/pacts/{pact_id}` | | `{user_id: {"under_review": bool, "unusual": [...] only for you}}` |
| POST | `/fair-play/flags/{flag_id}/resolve` | | demo only (`DEMO_MODE`): clear a flag |

**For Reyan:** add `("fair_play.routes", None, None)` to `OPTIONAL_ROUTERS` in `main.py` (it
overrides `current_user` like the other modules), a "Report" button on another member's row
(reason picker from `/fair-play/reasons`), and an "under review" badge from `/fair-play/pacts/{id}`.

Rules for this folder: see `ROLES.md` and `CLAUDE.md` at the repo root.
