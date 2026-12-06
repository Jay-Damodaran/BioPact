# /demo

**Owner:** Jay ("demo controls: whoever finishes first", `ROLES.md`)

Ready-made pacts so every screen has content during the demo. Calls the owning modules
only (pact_services, login_consent, goal_compiler, coupon_catalog, scoring_engine); writes
no table directly. Real participants take part on the basis of their hackathon data
consent, with raw-number sharing off (`DECISIONS.md`, "Season replay and demo pacts").

## Setup (run once, in this order)

```bash
python -m data_sync --days 14              # real participants (needs the org key; skip on a copied database)
python -m data_sync.seed                   # 6 demo people with 6 weeks of history
python -m demo.seed_pacts                  # 5 demo pacts, scored and (one) settled
python -m scoring_engine.replay            # check the season replay story (also: --goal sleep)
DEMO_MODE=true uvicorn main:app            # then pick a person on the login screen
```

Rerunning any of these is safe. `python -m data_sync.seed --clear` removes the demo people's data.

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

## What to say (talking points)

- **Season replay** (`GET /replay`): "Same real data from this room, three ways to rank it.
  Raw steps crowns one person, improvement against your own normal crowns someone else."
- **Steps showdown:** "Leo walks the most every day, but he's last: we rank how much you
  beat your *own* normal, so Maya, a beginner, can beat an athlete."
- **Gym race, Sam:** "Sam logged by far the most workouts and scores zero. He doubled his
  training in two weeks, and sudden spikes like that raise injury risk, so training above
  1.5x his usual week doesn't count. Overtraining can't win a BioPact." (If someone asks:
  the cap never blocks what the goal itself asks for, and it only applies to raw and
  improvement ranking.)
- **Gym race, Alex:** "Alex rested on days his recovery score was low. Those days are
  excused: they don't count against him, but resting can't win either."
- **Sleep squad:** "Seven to nine hours is a range: eleven hours doesn't beat eight."
- **Last week's steps:** the settled pact: winner, coupon, and the AI debrief.
- **Fair play:** flags never store health values, and nobody is removed on reports or
  flags alone: it takes both.
- **Privacy:** members see progress and rank, never heart rate, HRV or recovery, and raw
  numbers only if a person opts in.

