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

Needs Xcode 16 or newer (the project uses Xcode's folder-synced format). Built and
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

1. On the laptop, start the backend from the repo root (Python 3.10+):
   ```bash
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   DEMO_MODE=true .venv/bin/uvicorn main:app --port 8000
   ```
2. In the app: Account → Server → turn on **Use live data**, keep `http://localhost:8000`,
   tap **Load demo people**, pick someone.

If the server can't be reached, the app shows a notice and keeps the demo data.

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
| `BioPact/Screens/` | The five tabs and the sheets |
| `BioPact/Screens/BeforeYouStartView.swift` | Terms and code of conduct (`terms/CODE_OF_CONDUCT.md`), shown until the person agrees. To show it again in the simulator: remove the app, then ⌘R |
| `Config/Info.plist` | Allows plain HTTP to the server on the same Mac or local network |

Privacy follows the repo rules: leaderboards show progress and place, never raw heart
rate, HRV or recovery; nothing health-related is logged.
