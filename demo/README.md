# /demo

**Owner:** Jay ("demo controls: whoever finishes first", `ROLES.md`)

Ready-made pacts so every screen has content during the demo. Calls the owning modules
only (pact_services, login_consent, goal_compiler, coupon_catalog, scoring_engine); writes
no table directly. Real participants take part on the basis of their hackathon data
consent, with raw-number sharing off (`DECISIONS.md`, "Season replay and demo pacts").

```bash
python -m data_sync.seed        # demo people first (Maya, Leo, Sam, Priya, Jordan, Alex)
python -m demo.seed_pacts       # then the pacts; rerunning skips pacts that already exist
```

Dates are relative to the anchor: the day after the last real data (`--anchor` to change).

| Pact | Goal | Ranking | Members | Shows |
|---|---|---|---|---|
| steps-showdown | Beat your normal steps | improvement | Maya, Leo + 4 real | a beginner beats an athlete; real people on the board |
| sleep-squad | Seven to nine hours | completion | Jordan, Priya, Alex + 3 real | partial credit, a range goal |
| gym-race | Three workouts a week | raw (race) | Sam, Alex, Leo | the load cap: Sam trains most, earns nothing extra; Alex's excused rest days |
| priya-meditation | Meditate most days | completion (solo) | Priya | a solo pact at 100% |
| last-week-steps | Beat your normal steps | improvement | Leo, Maya + 3 real | finished and settled: winner, coupon, debrief |

Real participants are chosen by most days of data and must pass
`scoring_engine.interface.check_eligibility` (a usable normal). Raw ranking shows totals
to other members, so only the all-demo pact uses it.
