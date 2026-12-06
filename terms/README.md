# /terms

What people agree to when they start using BioPact.

| File | What |
|---|---|
| `CODE_OF_CONDUCT.md` | The code of conduct: 8 short rules plus the detail behind them |

Where people see it:
- **iPhone app:** `ios/BioPact/Screens/BeforeYouStartView.swift` shows the terms and the 8 rules
  on first launch, until the person taps **I agree**. Its text is a copy of these rules and of the
  server's terms (`TERMS` in `login_consent/service.py`): change all three together.
