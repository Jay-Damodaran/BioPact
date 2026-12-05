# /coupon_catalog

**Owner:** Bilal (Person 2: AI + rewards)

Sponsor coupons as a non-money reward. Team decisions (Jay, 2026-12-05):
- **The coupon goes to first place** of each pact. Ties share first place, and each tied winner gets a coupon.
- **The pact creator chooses how first place is decided:** improvement against each person's own baseline, or raw performance. Ranking uses `goal_compiler.rules.ranking_score` and `places`; see `goal_compiler/README.md`.
- **The pact creator chooses the reward:**
  - **a surprise:** picked from the catalogue to fit the goal, and hidden until opened after the pact; or
  - **a specific offer** chosen from the catalogue when creating the pact, which members see up front.

Choices of my own (Bilal), easy to change:
- In a **solo pact**, the member "wins" if they completed the pact.
- A winner with **fewer than 4 days of data** gets nothing, so taking the band off can never win.
- If a **chosen offer sold out or expired** by the end of the pact, the winner gets a surprise instead.

**Sponsors never see who got a coupon, or any health data.**

All offers in `seed_offers.json` are **demo offers with made-up codes**. SensorBio is the first sponsor in the mock-up; every other brand is a generic placeholder.

## Files

| File | What it does |
|---|---|
| `reward_rules.py` | `PactOutcome` (the input contract) and eligibility. Pure code |
| `service.py` | Offers, checking a chosen offer, issuing coupons, wallet, reveal, redeem, sponsor stats |
| `store.py` | The only code that touches the coupon tables (`coupon_offers`, `coupon_issued` in the one database file) |
| `routes.py` | HTTP endpoints (below) |
| `seed_offers.json` | Demo offers |

## For Reyan (pact creation, settlement, app)

**Pact creation:** store two fields on the pact.
- `reward_choice`: `"surprise"` or `"chosen"`.
- `offer_id`: only when chosen. Show the list from `GET /coupons/offers?category=<rule category>`, and check the pick with `coupon_catalog.service.check_offer_choice(offer_id)`, which raises `CouponError` if the offer is unavailable.

**Settlement**, once per finished pact:
```python
from goal_compiler.rules import places, ranking_score
from coupon_catalog.reward_rules import PactOutcome, Winner
from coupon_catalog.service import issue_rewards

scores = {m: ranking_score(rule, day_results[m], pact.scoring_mode) for m in members}  # "improvement" | "raw"
place = places(scores)                                                                   # ties share 1
winners = [m for m in members if place[m] == 1]    # solo pact: [member] if period.completed else []
issue_rewards(PactOutcome(
    pact_id=str(pact.id), category=rule.category,
    reward_choice=pact.reward_choice, offer_id=pact.offer_id,
    winners=[Winner(user_id=m, days_with_data=periods[m].days_with_data) for m in winners],
))   # safe to call twice; returns the winners' wallet entries
```

**Endpoints** (mount with `app.include_router(coupon_catalog.routes.router)`). The user comes from the `X-User-Id` header until login_consent has real login. Then override it with `app.dependency_overrides[coupon_catalog.routes.current_user] = ...`.

| Method | Path | Returns |
|---|---|---|
| GET | `/coupons/offers?category=sleep` | the "choose a reward" list, no codes |
| GET | `/coupons/offers/{offer_id}` | one offer if still available, else 404 |
| GET | `/coupons/wallet` | the user's coupons; unopened surprises show only a `teaser` |
| POST | `/coupons/{id}/reveal` | opens a surprise: sponsor, discount, code |
| POST | `/coupons/{id}/redeem` | "Use coupon" (must be opened first) |
| GET | `/coupons/sponsors/{sponsor}/stats` | totals per offer; counts under 5 show as `"<5"` |
| POST | `/coupons/demo-drop` | `PactOutcome` → coupons on cue. **Only when `DEMO_MODE=true`** |

## For Jay (fair_play)

Each coupon stores its `reason` ("first place") and whether it was a surprise or chosen, never health numbers. It can be audited without exposing data.

## Startup

Call `coupon_catalog.service.seed_offers()` once when the app starts (safe to repeat).

## Tests

`python -m pytest coupon_catalog -q`
