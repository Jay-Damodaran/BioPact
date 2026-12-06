# /ios: BioPact iPhone app (SwiftUI)

**Owner:** Bilal (branch `bilal/ios-app`). Not in `ROLES.md` yet.

A native SwiftUI version of BioPact. It works fully on demo data with no server. With
"live data" turned on, it talks to the same FastAPI backend as the web app (`main.py`).

Design: white pages with big, tightly set headlines, a coral-red rewards header with
contour lines, rounded cards, black pill buttons, a dark live-pact screen and a floating
capsule tab bar. BioPact's own name, icons (SF Symbols) and artwork only; no third-party
brand assets.

| Tab | What it shows |
|---|---|
| Today | Headline and pill buttons, your pacts, trending goals |
| Goals | Describe a goal in your words, browse goals by category, goal detail with "test on my past data" and "start a pact" |
| Rewards | How close you are to first place, benefits, how first place is decided, partner perk, rewards wallet (open surprises, use coupons) |
| Pact | Dark header with the pact, Pact Pass QR to invite friends, cheers; leaderboard (progress and place only) |
| Account | Greeting, Pact Pass, pact history, wallet, saved goals, privacy and sharing, wristband, server settings |

## Run it on your laptop

Needs Xcode 16.3 or newer and iOS 18 (the SensorBio SDK's minimums). Built and
checked on the Mac mini without Xcode, so the first build happens on the laptop.

```bash
# first time
git clone https://github.com/Jay-Damodaran/BioPact.git
cd BioPact
git checkout bilal/ios-app

# after that, to get new changes
git pull

open ios/BioPact.xcodeproj
```

In Xcode: pick an iPhone simulator at the top, then press ⌘R. A simulator needs no signing.
For a real iPhone: target **BioPact** → Signing & Capabilities → choose your team.

New Swift files dropped into `ios/BioPact/` are picked up automatically (no project edits).

## Live data (optional)

1. On the Mac, from the repo root (Python 3.10+), with `DEMO_MODE=true` in `.env`:
   ```bash
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once
   .venv/bin/python -m data_sync.seed && .venv/bin/python -m demo.seed_pacts   # once
   .venv/bin/python -m uvicorn main:app --host 0.0.0.0
   ```
2. In the app: **Account** tab → **Log in**. If the server isn't at the default address, tap
   **Server: …** under the login form (or Account → Developer → Server and data) and set it:
   - **Simulator:** `http://127.0.0.1:8000`
   - **Real iPhone:** `http://<Mac's name>.local:8000` (name from `scutil --get LocalHostName`)
     or `http://<Mac's address>:8000` (address from `ipconfig getifaddr en0`). Same Wi-Fi
     as the Mac; tap Allow if the phone asks about the local network.
3. Log in with an email and password (e.g. from `demo.claim_account`), or tap a demo person
   (Maya has a won pact). Logging in turns live data on; Developer → Use live data turns it off.

If the server can't be reached, the app shows a notice and keeps the demo data.
"Connection refused" on a real iPhone means the address points at the phone itself
(`127.0.0.1`/`localhost`), or the server wasn't started with `--host 0.0.0.0`.

## Live heart rate (SensorBio SDK)

Pact tab → **Bounce-back** (or Account → Wristband → Live heart rate). It uses the SensorBio
mobile SDK (`mobile_sensorbio_sdk_ios_binary`, exact version 7.0.0; Xcode fetches it on first
open) to sign in, pair the wristband over Bluetooth, and record live heart rate. After a
stressful moment it shows the peak, the drop in the minute after the peak, and how long until
heart rate is back near where it started.

Needs:
- **A real iPhone on iOS 18+** (Bluetooth doesn't work in the simulator) and Xcode 16.3+.
- **`SENSORBIO_SDK_KEY=sbsk_...` in the server's `.env`** (platform.sensorbio.com → Developer
  Tools → SDK key). The server swaps it for a single-use token at `POST /sdk/token`
  (`sensorbio_sdk/`); the key never reaches the phone.
- A BioPact login in the app (Account tab → Log in).
- A wristband that isn't someone else's: pairing links the band to the SensorBio account the
  SDK creates for this BioPact person.

Heart rate stays on the phone and in the person's SensorBio account; BioPact's server never
receives it.

## Files

| Path | What |
|---|---|
| `BioPact/BioPactApp.swift` | App entry and the tab container |
| `BioPact/Components/Theme.swift` | Colours, spacing, card style |
| `BioPact/Components/Components.swift` | Headlines, pill buttons, rows, search bar, progress, contour lines, QR code |
| `BioPact/Components/FloatingTabBar.swift` | The floating capsule tab bar |
| `BioPact/Data/Models.swift` | Goals, pacts, coupons, ranking modes, demo data |
| `BioPact/Data/APIClient.swift` | Calls to the BioPact server (session cookie login) |
| `BioPact/Data/AppModel.swift` | App state: demo data or live data |
| `BioPact/Data/BandLink.swift` | SensorBio SDK: sign-in, pairing, live heart rate, bounce-back numbers |
| `BioPact/Screens/BounceBackView.swift` | Bounce-back screen and the pairing sheet |
| `BioPact/Screens/` | The five tabs and the sheets |
| `Config/Info.plist` | Allows plain HTTP to the server on the same Mac or local network |

Privacy follows the repo rules: leaderboards show progress and place, never raw heart
rate, HRV or recovery; nothing health-related is logged.
