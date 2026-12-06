# /coupon_catalog

**Owner:** Bilal (Person 2: AI + rewards)

Sponsor coupons as a non-money reward. Team decisions (Jay, 2026-12-05; `DECISIONS.md`):
- **The coupon goes to first place**: rank 1 in the scoring engine's `PactStanding`. Ties share first place, and each tied winner gets a coupon. This module never ranks anyone.
- **The pact creator chooses how first place is decided** (`Pact.ranking_mode`: completion, improvement or raw). The scoring engine applies it.
- **The pact creator chooses the reward:**
  - **a specific offer** from the catalogue (`Pact.reward_coupon_id`), shown to members up front, or kept hidden until opened if `Pact.reward_is_surprise` is true; or
  - **no offer** (`reward_coupon_id` empty): a **surprise** picked at the end to fit the goal, hidden until opened.

Choices of my own (Bilal), easy to change:
- In a **solo pact**, the member "wins" if they completed the pact.
- A winner with **fewer than 4 days of data** gets nothing, so a pact where nobody wore the band (everyone tied at rank 1) gives out no coupons.
- If a **chosen offer sold out or expired** by the end of the pact, the winner gets a surprise instead.

**Sponsors never see who got a coupon, or any health data.**

All offers in `seed_offers.json` are **demo offers with made-up codes**. SensorBio is the first sponsor in the mock-up; every other brand is a generic placeholder.

## Tables (all in the one database file)

| Table | Owner of the model | What |
|---|---|---|
| `coupon` | Jay (`DB/coupons_DB/models.py`) | The offer catalogue: sponsor, title, description, `goal_tags` (the goal category it fits, or `any`), active. `Pact.reward_coupon_id` points here |
| `coupon_offer_terms` | this module (`store.py`) | Per offer: discount text, code prefix, how many are left, expiry, demo flag |
| `coupon_issued` | this module (`store.py`) | The wallet: one coupon per winner per pact, its code, opened and used times |

If Jay adds the terms columns to `Coupon` later, only `store.py` changes. This module is the only writer of all three.

## Files

| File | What it does |
|---|---|
| `reward_rules.py` | `PactOutcome` (the input contract) and eligibility. Pure code |
| `service.py` | Offers, checking a chosen offer, issuing coupons, wallet, reveal, redeem, sponsor stats |
| `store.py` | The two extra tables and the database connection |
| `routes.py` | HTTP endpoints (below) |
| `seed_offers.json` | Demo offers |

## For Reyan (pact creation, settlement, app)

**Pact creation:** show `GET /coupons/offers?category=<rule category>`. If the creator picks one, check it with `coupon_catalog.service.check_offer_choice(coupon_id)` (raises `CouponError` if unavailable) and store it as `Pact.reward_coupon_id`. "Keep it a surprise" = `reward_is_surprise = True`.

**Settlement**, once per finished pact whose reward is a coupon (not a friend reward):
```python
from coupon_catalog.reward_rules import PactOutcome, Winner
from coupon_catalog.service import issue_rewards

# rank 1 in the latest PactStanding for this pact (ties share it); solo: the member if completed
winners = [s.user_id for s in latest_standings if s.rank == 1]
issue_rewards(PactOutcome(
    pact_id=pact.id, category=rule.category,
    reward_coupon_id=pact.reward_coupon_id, reward_is_surprise=pact.reward_is_surprise,
    winners=[Winner(user_id=u, days_with_data=<that member's DailyScore rows with a raw_value>) for u in winners],
))   # safe to call twice; returns the winners' wallet entries
```
`RewardGrant` (your table) can record the grant with the same `coupon_id`.

**Endpoints** (mount with `app.include_router(coupon_catalog.routes.router)`). The user is the `X-User-Id` header (our `User.id`) until login_consent has real login. Then override it with `app.dependency_overrides[coupon_catalog.routes.current_user] = ...`.

| Method | Path | Returns |
|---|---|---|
| GET | `/coupons/offers?category=sleep` | the "choose a reward" list, no codes |
| GET | `/coupons/offers/{coupon_id}` | one offer if still available, else 404 |
| GET | `/coupons/wallet` | the user's coupons; unopened ones show only a `teaser` |
| POST | `/coupons/{id}/reveal` | opens a hidden reward: sponsor, discount, code |
| POST | `/coupons/{id}/redeem` | "Use coupon" (must be opened first) |
| GET | `/coupons/sponsors/{sponsor}/stats` | totals per offer; counts under 5 show as `"<5"` |
| POST | `/coupons/demo-drop` | `PactOutcome` → coupons on cue. **Only when `DEMO_MODE=true`** |

## For Jay (fair_play)

Each coupon stores its `reason` ("first place") and whether it was a surprise or chosen, never health numbers. It can be audited without exposing data.

## Startup

Call `coupon_catalog.service.seed_offers()` once when the app starts (safe to repeat).

## Tests

`python -m pytest coupon_catalog -q`
