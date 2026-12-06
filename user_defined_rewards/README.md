# /user_defined_rewards

**Owner:** Bilal (Person 2: AI + rewards)

Friend groups write their own reward for first place, like "winner picks the restaurant".
Team decisions (`DECISIONS.md`): the reward goes to **first place** (rank 1 in the scoring
engine's `PactStanding`; ties share it), and the pact creator picks **one** reward per pact,
a sponsor coupon or a friend reward. So a friend reward is one line of text, saved in Jay's
`FriendReward` table (`DB/coupons_DB/models.py`) and linked as `Pact.reward_friend_id`.
This module is the table's only writer.

Rules, from the research ("keep it trivial"):
- **Never money or bets.** Text mentioning cash, $, bets, Venmo and similar is rejected.
- **Nothing harmful.** No drinking dares, fasting or skipped sleep.
- Only its author can remove a reward, and only while no pact uses it.

(The earlier version also had forfeits for people who missed their normal, and rewards for
everyone who beat their normal. Both were dropped to match "rewards go to first place".)

## For Reyan (pact_services, app)

**Pact creation:** the creator writes a reward (`POST /user-rewards`) or picks one they wrote
before (`GET /user-rewards/mine`). Check the choice with `user_defined_rewards.service.get_reward(id)`
(raises `RewardError` if it's gone) and store it as `Pact.reward_friend_id`.

**Settlement**, at the end of a pact (this is what `pact_services.integrations.resolve_friend_rewards` already sends):
```python
from user_defined_rewards.service import MemberStanding, resolve

outcomes = resolve(pact.id, [MemberStanding(user_id=m, place=place[m]) for m in members])  # place from PactStanding
# [] when the pact's reward isn't a friend reward; otherwise one outcome:
# reward_id, kind ("reward"), text, created_by, recipients [user ids in first place]
```

**Endpoints** (mount with `app.include_router(user_defined_rewards.routes.router)`; user from the `X-User-Id` header, our `User.id`, for now):

| Method | Path | Body |
|---|---|---|
| GET | `/user-rewards/mine` | |
| POST | `/user-rewards` | `{"text": "Winner picks the restaurant"}` |
| GET | `/user-rewards/{id}` | |
| DELETE | `/user-rewards/{id}` | author only, while no pact uses it |

Rejected text returns 422 with a friendly message to show the user.

## Tests

`python -m pytest user_defined_rewards -q`
