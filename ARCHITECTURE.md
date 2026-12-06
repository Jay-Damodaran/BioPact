# BioPact architecture: call graph and data flow

Drawn from the team's whiteboard (module list) and the `pact_services` breakdown.
GitHub renders the diagrams below. To edit one, change the Mermaid text, or paste
it into https://mermaid.live to preview.

**Rule for every diagram: arrows point one way.** A module only calls the modules
below it, never back up. That is what lets three people (and their agents) work in
different folders at the same time.

## Modules

| Module | Job |
|---|---|
| `/app` | Web app in plain HTML + JavaScript first, Swift later. Calls the backend only, never a database |
| `/login_consent` | Who you are, and what you agreed to share. Open question: our own users table or "Sign in with SensorBio" (OAuth) |
| `/pact_services` | Joining pacts, inviting friends, solo pacts, matchmaking, end-of-pact settlement |
| `/goal_compiler/agent` | Free-text goal → rule JSON (which metrics, which thresholds), using the Claude API |
| `/scoring_engine` | Baselines, daily scores, tiers, rankings |
| `/data_sync` | Pulls up-to-date SensorBio data for every user |
| `/messaging` | Sends cheers between pact members. Delivered once, **not stored** |
| `/coupon_catalog` | Sponsor coupons and which goals they fit |
| `/user_defined_rewards` | Friend groups add their own reward to a pact ("loser buys lunch") |
| `/fair_play` | User reports of suspicious activity, plus automatic flags |
| `/DB` | SQLite. `goal_DB`, `bioprofiles_DB`, `pacts_DB`, `coupons_DB` |

## 1. Call graph: modules

Who calls whom. Solid arrow = function or API call. Dotted arrow = external service.

```mermaid
flowchart TD
    APP["/app<br/>HTML + JavaScript, Swift later"]

    subgraph API["Backend (FastAPI)"]
        LC["/login_consent"]
        PS["/pact_services"]
        GC["/goal_compiler/agent"]
        MSG["/messaging"]
        FP["/fair_play"]
        CC["/coupon_catalog"]
        UDR["/user_defined_rewards"]
        SE["/scoring_engine"]
        DS["/data_sync"]
    end

    SB[("SensorBio REST API")]
    CLAUDE[("Claude API")]

    APP --> LC
    APP --> PS
    APP --> GC
    APP --> MSG
    APP --> FP
    APP --> CC
    APP --> SE

    PS --> LC
    PS --> GC
    PS --> SE
    PS --> CC
    PS --> UDR
    MSG --> PS
    FP --> PS
    FP --> SE
    GC -.-> CLAUDE
    DS -.-> SB
    LC -.->|optional OAuth| SB
```

Notes:
- `/app` reads leaderboards from `/scoring_engine` and coupons from `/coupon_catalog`, but every pact change goes through `/pact_services`.
- `/messaging` asks `/pact_services` who is in a pact before delivering a cheer.
- `/fair_play` flags or removes a member through `/pact_services` (membership), never by writing the pact tables itself.
- `/data_sync` and `/scoring_engine` run on their own ("Sync now" button or a timer). Nothing calls `/data_sync` except that trigger.

## 2. Call graph: inside `/pact_services`

```mermaid
flowchart TD
    R["routes.py<br/>FastAPI endpoints, no logic"]
    INV["invites.py<br/>friend invite codes"]
    MM["matchmaking.py<br/>queue + grouping strangers"]
    LIFE["lifecycle.py<br/>open → active → ended"]
    CR["creation.py<br/>goal rule → new pact<br/>solo = create mode=solo"]
    MEM["membership.py<br/>join, leave, targets, baselines"]
    SET["settlement.py<br/>end-of-pact results + rewards"]
    ST["store.py<br/>only code that touches pacts_DB"]

    R --> INV
    R --> MM
    R --> CR
    R --> MEM
    INV --> MEM
    MM --> CR
    MM --> MEM
    LIFE --> SET
    CR --> ST
    MEM --> ST
    INV --> ST
    MM --> ST
    LIFE --> ST
    SET --> ST

    MEM -.->|consent check| LC["/login_consent"]
    MEM -.->|baseline, tier| BIO[("bioprofiles_DB")]
    CR -.->|approved rule| GC["/goal_compiler"]
    SET -.->|daily scores| SE["/scoring_engine"]
    SET -.->|coupons| CC["/coupon_catalog"]
    SET -.->|friend rewards| UDR["/user_defined_rewards"]
```

How each pact mode runs through it:

| Mode | Calls |
|---|---|
| Solo | `creation(mode="solo")` → `membership.join(creator)` |
| Friends | `creation(mode="friends")` → `membership.join(creator)`, then `invites.create` → friend accepts → `membership.join(friend)` |
| Matched | `matchmaking.enqueue(user, goal)` → `matchmaking.run` → for each group of 4–6: `creation(mode="matched")` → `membership.join(each member)` |
| All | `lifecycle` (open → active → ended) → `settlement` |

## 3. Data flow

Where data comes from, which module transforms it, and where it is stored.

```mermaid
flowchart LR
    SB[("SensorBio REST API")] -->|sleep, steps, scores,<br/>activities, biometrics| DS["/data_sync"]
    DS -->|daily metrics per user| BIO[("bioprofiles_DB")]

    USER(["User"]) -->|goal in plain words| GC["/goal_compiler"]
    GC <-->|cache lookup| GOAL[("goal_DB<br/>rules + user_approved flag")]
    GC <-->|new goal → rule JSON| CLAUDE[("Claude API")]

    GOAL -->|approved rule| PS["/pact_services"]
    USER -->|join / invite / find a match| PS
    LC["/login_consent"] -->|consent records| PS
    BIO -->|baseline, tier| PS
    PS -->|pacts, members, invites,<br/>match_queue| PACTS[("pacts_DB")]

    BIO -->|daily metrics| SE["/scoring_engine"]
    GOAL -->|rule| SE
    PACTS -->|who is in which pact| SE
    SE -->|baselines, tiers| BIO
    SE -->|daily scores, rankings| SCORES[("scores table")]

    SCORES -->|results at pact end| SET["settlement<br/>(in /pact_services)"]
    SET -->|issue_reward| COUP[("coupons_DB")]
    UDR["/user_defined_rewards"] -->|friend rewards| SET
    SET -->|reward grants, tier changes| PACTS

    SCORES -->|leaderboard| APP["/app"]
    PACTS -->|pact pages| APP

    USER -->|cheer| MSG["/messaging"]
    MSG -->|delivered once, not stored| APP

    BIO -->|unusual data| FP["/fair_play"]
    USER -->|report| FP
    FP -->|flag / remove member| PS
```

## 4. Who owns which data store

Each store has one writer, so two agents never write the same table.

| Store | Written by | Read by |
|---|---|---|
| `goal_DB` (rules, cache, `user_approved`) | `/goal_compiler` | `/pact_services`, `/scoring_engine` |
| `bioprofiles_DB` (daily metrics) | `/data_sync` | `/scoring_engine`, `/fair_play` |
| `bioprofiles_DB` (baselines, tiers) | `/scoring_engine` | `/pact_services` (membership, matchmaking) |
| scores table (daily scores, rankings) | `/scoring_engine` | `/pact_services` (settlement), `/app` |
| `pacts_DB` (pacts, members, invites, match_queue, reward grants) | `/pact_services` (`store.py` only) | `/scoring_engine`, `/messaging`, `/app` |
| `coupons_DB`: offers and issued coupons (`coupon_offers`, `coupon_issued`) | `/coupon_catalog` (settlement calls `issue_reward`) | `/app` (wallet), sponsors (totals only) |
| `coupons_DB`: friend-defined rewards (`pact_user_rewards`, `pact_user_reward_acceptances`) | `/user_defined_rewards` | `/pact_services` (settlement calls `resolve`), `/app` |
| consent records, users | `/login_consent` | `/pact_services` |
| fair-play reports and flags | `/fair_play` | `/pact_services` |
| cheers | nobody: held in memory until delivered once | — |

## 5. Decisions still open

1. ~~One SQLite file or several?~~ **Decided (Jay, 2026-12-05): one file**, `DB/data/biopact.db` (`configs.DB_PATH`). `goal_DB`, `bioprofiles_DB`, `pacts_DB` and `coupons_DB` are groups of tables inside it; each module prefixes its table names.
2. **Login:** our own users table, or "Sign in with SensorBio" (OAuth). OAuth needs a `client_id` and `client_secret` from SensorBio staff.
3. **Scores as an input to settlement:** the scoring engine writes daily scores to a table that pact services reads. Pact services never calculates scores itself.
4. **Tiers:** calculated by the scoring engine and stored in `bioprofiles_DB`. Matchmaking and membership only read them.

## Decisions made (Jay, 2026-12-05)

- **One database file** (see 1 above).
- **Rewards go to first place.** The pact creator picks how first place is decided: improvement from each person's own baseline, or raw performance (`goal_compiler.rules.ranking_score` + `places`; ties share first).
- **The pact creator picks the coupon:** a surprise from the catalogue (fits the goal, hidden until opened), or a specific offer chosen up front.

## Not on the whiteboard yet

- AI debrief at the end of a pact (fits in `/goal_compiler` or its own folder)
- Live "bounce-back duel" (phone app with the SensorBio SDK, a live relay and a big-screen chart). Optional
- Season replay and demo controls (frozen seed data, skip to the end of a pact)
- Coupon issuing and redemption counts (the board has only the catalogue)
