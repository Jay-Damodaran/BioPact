# /user_defined_rewards

**Owner:** Bilal (Person 2: AI + rewards)

Friend groups add their own playful stakes to a pact, like "winner picks the restaurant".
Rules, from the research ("keep it trivial and opt-in"):
- **Never money or bets.** Text mentioning cash, $, bets, Venmo and similar is rejected.
- **Nothing harmful.** No drinking dares, fasting or skipped sleep.
- **A reward** is something someone gives. It goes to:
  - **first place**, decided the way the pact creator chose (improvement from baseline or raw performance; ties share it);
  - **everyone who beat their normal**; or
  - the **whole group if the team wins**.
- **A forfeit** is a playful dare ("pick the playlist"). It applies only to members who **missed their normal and opted in** to that forfeit. There is no "last place" option.
- At most 3 per pact. Only the person who added one can remove it.

Tables (`pact_user_rewards`, `pact_user_reward_acceptances`) live in the one database file. This module is their only writer.

## For Reyan (pact_services, app)

**Settlement**, at the end of a pact:
```python
from user_defined_rewards.service import MemberStanding, resolve

outcomes = resolve(str(pact.id), [
    MemberStanding(user_id=..., place=place[member],   # goal_compiler.rules.places(...)
                   beat_normal=..., team_won=...)
    for each member
])
# each outcome: reward_id, kind ("reward" | "forfeit"), text, created_by, recipients [user ids]
```

**Membership checks:** this module calls `pact_services.membership.is_member(pact_id, user_id) -> bool` once it exists. Until then, anyone may add a reward to any pact id.

**Endpoints** (mount with `app.include_router(user_defined_rewards.routes.router)`; user from the `X-User-Id` header for now):

| Method | Path | Body |
|---|---|---|
| GET | `/user-rewards?pact_id=...` | |
| POST | `/user-rewards` | `{"pact_id", "kind": "reward" \| "forfeit", "text", "applies_to"}` |
| POST | `/user-rewards/{id}/accept` | opt in to a forfeit |
| DELETE | `/user-rewards/{id}` | creator only |

`applies_to` for a reward: `top_finisher`, `everyone_who_beat_their_normal` or `whole_group_if_team_wins`. For a forfeit: `everyone_who_missed`. Rejected text returns 422 with a friendly message to show the user.

## Tests

`python -m pytest user_defined_rewards -q`
