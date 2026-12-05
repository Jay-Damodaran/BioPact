# /coupon_catalog

**Owner:** Bilal (Person 2: AI + rewards)

Sponsor coupons as a non-money reward. Following the team notes and research:
- Everyone who **earns** a reward gets one, not just 1st place.
- **One per person per pact.**
- Rewards are **surprises** opened after the debrief, not prizes people play for.
- Each reward **fits the goal** (a sleep pact gets a sleep offer).
- **Comebacks** count.
- **Sponsors never see who earned a coupon or any health data.**

All offers in `seed_offers.json` are **demo offers with made-up codes**. SensorBio is the first sponsor in the mock-up; every other brand is a generic placeholder.

## Files

| File | What it does |
|---|---|
| `reward_rules.py` | Who earns what: `MemberResult` (the input contract) and `earned_reward()`. Pure code |
| `service.py` | Offers, issuing coupons, wallet, reveal, redeem, sponsor stats |
| `store.py` | The only code that touches the coupon tables (in `configs.COUPONS_DB_PATH`) |
| `routes.py` | HTTP endpoints (below) |
| `seed_offers.json` | Demo offers |

## Who earns what

At most one reward per member per pact, the first that applies:
1. moved up a tier (`promoted`)
2. beat their own normal (`beat_normal`)
3. completed the pact (`completed`)
4. came back after a missed day (`comeback_days > 0`)

Members with fewer than 4 days of data earn nothing, so taking the band off never pays.

## For Reyan (pact_services.settlement, app)

At the end of a pact, for each member:
```python
from coupon_catalog.reward_rules import MemberResult
from coupon_catalog.service import issue_reward

issue_reward(MemberResult(
    user_id=..., pact_id=str(pact.id), category=rule.category,
    completed=period.completed, beat_normal=..., comeback_days=period.comeback_days,
    days_with_data=period.days_with_data, promoted=...,   # promoted: matched pacts only
))   # safe to call twice; returns the wallet entry or None
```
`period` is `goal_compiler.rules.evaluate_period(...)`. `beat_normal` comes from the scoring engine.

**Endpoints** (mount with `app.include_router(coupon_catalog.routes.router)`). The user comes from the `X-User-Id` header until login_consent has real login. Then override it with `app.dependency_overrides[coupon_catalog.routes.current_user] = ...`.

| Method | Path | Returns |
|---|---|---|
| GET | `/coupons/offers?category=sleep` | public catalogue, no codes |
| GET | `/coupons/wallet` | the user's coupons; unopened ones show only a `teaser` |
| POST | `/coupons/{id}/reveal` | opens the surprise: sponsor, discount, code |
| POST | `/coupons/{id}/redeem` | "Use coupon" (must be opened first) |
| GET | `/coupons/sponsors/{sponsor}/stats` | totals per offer; counts under 5 show as `"<5"` |
| POST | `/coupons/demo-drop` | `MemberResult` → issues a reward on cue. **Only when `DEMO_MODE=true`** |

## For Jay (fair_play)

Each issued coupon stores `reward_type` and a plain `reason` ("beat their own normal"), never health numbers. It can be audited without exposing data.

## Startup

Call `coupon_catalog.service.seed_offers()` once when the app starts (safe to repeat).

## Tests

`python -m pytest coupon_catalog -q`
