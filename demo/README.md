# /demo: how to run the BioPact demo

**Owner:** Jay. Ready-made pacts so every screen has something to show. The scripts call
the owning modules only (pact_services, login_consent, goal_compiler, coupon_catalog,
scoring_engine) and write no table directly. Real participants take part on the basis of
their hackathon data consent, with raw-number sharing off (`DECISIONS.md`).

## 1. Before the demo (5 minutes, on the laptop you will present from)

Put this line in `.env` (it turns on the demo accounts and the demo buttons):

```
DEMO_MODE=true
```

Then, from the project folder:

```powershell
.venv\Scripts\python -m data_sync.seed       # the 6 demo people (safe to rerun)
.venv\Scripts\python -m demo.claim_account "Jay"   # each presenter: your name, your own email + password
.venv\Scripts\python -m demo.seed_pacts      # the demo pacts (safe to rerun)
.venv\Scripts\python -m demo.tidy_pacts      # demo people leave leftover copies of demo pacts
.venv\Scripts\python -m demo.check           # must end with READY
.venv\Scripts\python -m uvicorn main:app     # leave this running
```

**Claim your account before `demo.seed_pacts`.** It puts everyone who claimed into a finished
pact of real participants only, scored on the last week of real data, with a real winner.
Claiming changes nothing for anyone else. A pact that has already finished can't take new
members, so anyone who claims later won't be in it.

Open **http://127.0.0.1:8000** in the browser. (Git Bash works for the other commands: use
`.venv/Scripts/python`. Run `demo.claim_account` in PowerShell: its hidden password prompt
can hang in Git Bash.)

`demo.check` also tells you:
- **Which database the app is reading** (`Database: ...`). Everything you see comes from that
  one file.
- **How real participants are named.** The names come from that file:
  - the pseudonymised copy Jay sent shows them as **"Participant N"**. To use it, put it at
    `DB/data/biopact.db` (or set `DB_PATH` in `.env`) **before** starting the app, then rerun
    the two seed commands above.
  - a database you synced yourself from SensorBio shows **real names**.
  - The Season replay screen always shows "Participant N", whatever the database.
- **Who to log in as to show a won pact** (step 6 below): `maya@demo.biopact`.

If there is no data at all, the real participants need a sync first:
`.venv\Scripts\python -m data_sync --days 14` (needs the SensorBio key; takes a few minutes).

**Dates:** the demo pacts are dated around the last real data. The gym race's last day is
**Dec 6**, so it stays active through Dec 6 and the app ends it automatically on Dec 7.

## 1b. Presenting from another laptop (e.g. Bilal's Mac, with the iPhone app)

**On Jay's laptop** (where the real data is), make a copy to send:

```powershell
.venv\Scripts\python -m demo.make_copy --keep "Jay"     # -> DB\data\biopact_share.db
```

It keeps all data, pacts and scores. Every real participant except the presenters named with
`--keep` becomes **"Participant N"**, and all logins are removed. Send the file **directly**
(AirDrop, USB, a private message), never as a public link, and never commit it.

**On the Mac**, in Terminal from the BioPact folder (first time: `git clone
https://github.com/Jay-Damodaran/BioPact.git`):

```bash
git checkout main && git pull
python3 -m venv .venv                                 # first time only
.venv/bin/pip install -r requirements.txt             # first time only

# Use the copy as the database (stop the app first if it is running: Ctrl+C)
rm -f DB/data/biopact.db-wal DB/data/biopact.db-shm   # leftovers from the old database
mv DB/data/biopact.db DB/data/biopact_old.db 2>/dev/null   # keep the old one, just in case
cp ~/Downloads/biopact_share.db DB/data/biopact.db

# .env: must contain DEMO_MODE=true. Leave SENSORBIO_ORG_API_KEY out (no syncing needed).
grep -q "^DEMO_MODE=true" .env 2>/dev/null || echo "DEMO_MODE=true" >> .env

.venv/bin/python -m demo.claim_account "Jay"          # Jay: your own email + a password
.venv/bin/python -m demo.tidy_pacts                   # demo people leave leftover pacts (e.g. Maya's duplicate)
.venv/bin/python -m demo.check                        # must end with READY
.venv/bin/python -m uvicorn main:app --port 8000      # leave this running
```

No need to run `data_sync.seed` or `demo.seed_pacts` on the Mac: the copy already has
the demo people and pacts. (Rerunning them is harmless.) Real participants other than the
presenters can't claim a login on the Mac, because their names are pseudonymised there.

**The iPhone app (Xcode):**
1. Open `ios/BioPact.xcodeproj`, pick an iPhone simulator at the top, press **⌘R**.
2. In the app: **Account** tab → **Server** → turn on **Use live data**, keep
   `http://localhost:8000`.
3. **Log in**: tap **Show demo people** and tap a name (e.g. Maya), or type an email and
   password (Jay: the ones from `demo.claim_account`). To switch person: **Log out** on the
   same screen, then log in again.

**What to show where:** the iPhone app covers pacts, leaderboards (places and progress),
rewards and making a new pact. It has no Season replay, Report button or live cheers, and
its leaderboards don't show race totals. Show those in **Safari on the Mac** at
**http://127.0.0.1:8000** (same server, same logins):

| Step below | iPhone app | Safari (web app) |
|---|---|---|
| 1. Season replay | - | ✓ |
| 2. Steps showdown | ✓ **Pact** tab (or Today), pick *Beat your normal steps* | ✓ |
| 2.4 Cheer, 3. Report | - | ✓ |
| 4. Gym race (Sam's **0** total) | places only | ✓ shows the totals |
| 5. Sleep and solo | ✓ | ✓ |
| 6. Maya's win: **Rewards** tab → **Open reward** | ✓ | ✓ |
| 6b. Jay's real pact | ✓ | ✓ |
| 7. New pact: **Goals** tab | ✓ | ✓ |

## 2. The demo, click by click (about 5 minutes)

Every screen starts from the **Pacts** tab (bottom bar, or the BioPact logo).
**Logging in:**
- **Demo people:** email **`<name>@demo.biopact`**, password **`biopact-demo`** for all six:
  `maya`, `leo`, `sam`, `priya`, `jordan`, `alex`. The login screen lists them under 🧪 *Demo accounts*.
- **You (a real participant):** the email and password you chose in `demo.claim_account`.
- Other real participants are in the pacts but can't log in unless they claimed an account.
**To switch person:** click **Log out** (top right), then log in with the next email.
(5 wrong passwords in a row lock that email for 15 minutes, so type carefully.)

### Step 1. The problem: Season replay (log in as Maya)
1. Log in as **`maya@demo.biopact`** / **`biopact-demo`**.
2. On her Pacts screen, click the **🔁 Season replay** card.
3. **Say:** "This is real data from people in this room over the last week, ranked three ways.
   **Raw numbers** crowns whoever is already fittest. **% of the goal** gives a pile of ties.
   **Beat your normal** crowns someone else: anyone can win." Point at the three winners.
4. Click **7 hours of sleep a night** at the top: different winners again.

### Step 2. Beat your normal: the steps showdown (still Maya)
1. Go back to **Pacts**. Under *Active pacts*, click **Beat your normal steps**.
2. **Say:** "Maya is a beginner. Leo walks more than anyone here every single day, and he's
   **last**, because we rank how much you beat *your own* normal. Real people from the room
   are on this board too."
3. Point at the 🔒 line: "Members see places and points, never anyone's step count or
   heart data."
4. Click **Cheer** next to someone and pick a message: it pops up for them once, and isn't stored.

### Step 3. Fair play (still Maya, same pact)
1. Click **Report** next to someone, pick a reason, **Send report**.
2. **Say:** "Nobody is removed on a report alone. Our checks also have to flag their data:
   impossible values, sudden spikes, or two people sharing one wristband."

### Step 4. Overtraining can't win: the gym race (log in as Sam)
1. **Log out**, log in as **`sam@demo.biopact`**. Click **Three workouts a week**.
2. This one is a head-to-head race, so totals are shown. Leo 1st, Alex 2nd, **Sam last with 0**.
3. **Say:** "Sam logged by far the most workouts, and he scores zero. He doubled his training
   in two weeks. Sudden jumps like that raise injury risk, so training above 1.5x his usual
   week doesn't count. Overtraining can't win a BioPact."
   - *If asked:* the cap never blocks what the goal itself asks for, and it only applies to
     raw and beat-your-normal ranking.
4. **Say (about Alex):** "Alex rested on days his recovery score was low. Those days are
   excused: they don't count against him, but resting can't win either."

### Step 5. Sleep and solo (log in as Priya)
1. **Log out**, log in as **`priya@demo.biopact`**. Click **Seven to nine hours**: Priya is 1st.
   **Say:** "It's a range: eleven hours doesn't beat eight."
2. Back to **Pacts**, click **Meditate most days**: a solo pact, Priya at 100%.

### Step 6. Winning and rewards (log in as Maya again)
1. **Log out**, log in as **`maya@demo.biopact`**.
2. Under *Finished*, click the **Beat your normal steps** card with the gold **You won!**
   badge: **🏆 You won!** (If there is a second finished steps pact without the badge, that is
   an older demo pact won by a real participant: skip it.)
3. Click **Open my reward** (or the **Rewards** tab), then **Open it** to reveal the coupon.
4. **Say:** "The sponsor pays for rewards, and the winner is whoever improved most, not
   whoever was fittest to begin with."

### Step 6b. Real people, real result (log in as yourself)
1. **Log out**, log in with the email and password you chose in `demo.claim_account`.
2. Under *Finished*, click **Beat your normal steps**: six people from this hackathon,
   ranked on how much each beat their own normal last week. Your row says **YOU**.
3. **Say:** "That's us. Real wristband data from this weekend's participants, who agreed to
   share it for the hackathon. Nobody here can see anyone else's step count, only places."
4. If the winner is in the room and claimed an account, they log in and open their reward
   (`demo.check` says who). Otherwise say "...and congratulations to whoever took 1st."

### Step 7 (optional). Make a new pact live (any demo account)
1. Click the **New** tab.
2. Type a goal in your own words, e.g. *"I want to go to bed at the same time every night"*,
   and click **Check my goal**. (Needs the Anthropic key in `.env`. Without it, pick one of
   the **Popular goals** further down instead.)
3. **Say:** "Claude turns any goal into something the wristband can measure, and refuses
   unsafe ones." Click **Looks right**, choose **Friends**, then **Make the pact**.

## 3. If something goes wrong

| Problem | Fix |
|---|---|
| `demo.check` says NOT READY | Run the command it shows after `<-`, then `demo.check` again. |
| "That email and password don't match" for you | Rerun `demo.claim_account "<your name>"`: it sets a new password. |
| "Too many tries" | That email is locked for 15 minutes. Use another demo account meanwhile, or restart the app (stop with Ctrl+C, start again). |
| You aren't in the real pact | You claimed after `demo.seed_pacts` made it. It can't take new members: show it from a claimed teammate's login, or skip step 6b. |
| "Address already in use" when starting | The app is already running in another window: use that one, or add `--port 8001` and open http://127.0.0.1:8001. |
| Pages show nothing / "Please log in" | Reload the page, then log in again. |
| Want pseudonyms on the projector | Use the "Participant N" copy (see section 1) and run claim + seed on it. Your own row still says YOU. |

## 4. Don't click during the demo

- **↻ Sync my wristband**: with a SensorBio key it takes a couple of minutes.
- **Demo: skip to the end** (on a pact) and **Start/end pacts on schedule** (on Pacts): they
  end pacts for real and can't be undone. If you do want a live ending, use it last, on
  Priya's **Meditate most days**.
- **Run matchmaking**: nobody is waiting in the queue, so it does nothing visible.

## 5. Other talking points

- **Privacy:** heart rate, HRV, stress and recovery are never shown to anyone else. Raw
  numbers only in head-to-head races everyone opted into.
- **Leagues:** after a matched pact (strangers at the same level), 1st place moves up a
  fitness tier and last place moves down, like Duolingo leagues.
- **Next step:** a better "normal" for things people do on some days (workouts,
  meditation), so "beat your normal" works for those too (`DECISIONS.md`).

## What the demo pacts are

| Pact (title in the app) | Ranking | Members | Shows |
|---|---|---|---|
| Beat your normal steps (active) | beat your normal | Maya, Leo + 4 real | a beginner beats an athlete |
| Seven to nine hours | % of goal | Jordan, Priya, Alex + 3 real | a range goal |
| Three workouts a week | race (raw) | Sam, Alex, Leo | the overtraining cap, excused rest days |
| Meditate most days | % of goal (solo) | Priya | a solo pact |
| Beat your normal steps (finished) | beat your normal | Maya, Leo, Jordan, Alex | Maya won: reward, coupon |
| Beat your normal steps (finished, real) | beat your normal | 6 real participants, claimed accounts first | a real winner from real data |

Who sees which pacts: **Maya** steps + finished (won); **Leo** steps, race + finished;
**Sam** race; **Priya** sleep + meditation; **Alex** sleep, race + finished; **Jordan** sleep + finished.
Raw ranking shows totals, so only the all-demo race uses it.
