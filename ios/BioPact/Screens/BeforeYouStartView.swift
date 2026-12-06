import SwiftUI

/// "Before you start": BioPact's terms and code of conduct, shown once before the app can be
/// used, and again whenever `Agreement.version` changes. Text matches the server's terms
/// (login_consent/service.py) and terms/CODE_OF_CONDUCT.md.
/// Shown from RootView in BioPactApp.swift (`.beforeYouStart()`).
enum Agreement {
    /// Bump to ask everyone to agree again.
    static let version = "2026-12-06"

    static let terms = [
        "BioPact reads your SensorBio wristband data (sleep, activity, recovery) to score your pacts.",
        "Pact members see your progress against your own normal, your points and your place. They never see your heart-rate variability, stress or resting heart rate.",
        "Raw numbers such as steps or hours slept are shared only if you turn that on in Privacy and sharing.",
        "Sponsors never see your health data or your name. They only see how many coupons were used.",
        "BioPact is a wellness game, not medical advice. It does not diagnose anything.",
        "You can leave any pact at any time.",
    ]

    static let conduct: [(title: String, text: String)] = [
        ("Your data, your wristband", "Wear your own wristband, and don't share it or let anyone else wear it to boost your score."),
        ("No faking it", "Don't edit, simulate or game your data. Our checks look for impossible values, sudden spikes and shared devices."),
        ("Keep it kind", "Cheers are for encouragement. No insults, pressure, shaming or comments about anyone's body or health."),
        ("Respect privacy", "Don't screenshot or share other members' places or progress outside the pact, and don't try to work out anyone's health data."),
        ("Report honestly", "Use Report only when something really looks unfair. False or revenge reports break this code."),
        ("Your health comes first", "Never push through pain, illness or exhaustion to win. Rest is part of the game, and overtraining doesn't earn extra points."),
        ("Not medical advice", "If you have a health condition, check with a doctor before starting a new exercise or sleep goal."),
        ("One person, one account", "Use your own name and your own account."),
    ]

    static let consequences = "If you break these rules, we may remove you from a pact, hold back its reward, or close your account."
}

struct BeforeYouStartView: View {
    /// Nil when opened just to read (no agree button).
    var onAgree: (() -> Void)? = nil

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                DisplayTitle("Before you start", size: 38)
                Text("Here's what BioPact uses, who sees it, and how we play fair.")
                    .font(.system(size: 17)).foregroundStyle(Palette.secondary)

                section("The terms") {
                    ForEach(Agreement.terms, id: \.self) { line in
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text("•").foregroundStyle(Palette.red)
                            Text(line).font(.system(size: 16))
                        }
                    }
                }

                section("Code of conduct") {
                    ForEach(Array(Agreement.conduct.enumerated()), id: \.offset) { index, rule in
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text("\(index + 1).").font(.system(size: 16, weight: .semibold)).foregroundStyle(Palette.red)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(rule.title).font(.system(size: 16, weight: .semibold))
                                Text(rule.text).font(.system(size: 15)).foregroundStyle(Palette.secondary)
                            }
                        }
                    }
                    Text(Agreement.consequences).font(.system(size: 14)).foregroundStyle(Palette.secondary)
                }

                if let onAgree {
                    PillButton(title: "I agree", fullWidth: true, action: onAgree)
                    Text("BioPact is a wellness game, not medical advice.")
                        .font(.system(size: 13)).foregroundStyle(Palette.secondary)
                }
            }
            .padding(Metrics.side)
            .padding(.bottom, 40)
        }
        .background(Color.white)
    }

    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.system(size: 22, weight: .semibold))
            content()
        }
    }
}

/// Covers the app until the person agrees to the current terms and code of conduct.
private struct BeforeYouStartGate: ViewModifier {
    @AppStorage("agreedVersion") private var agreedVersion = ""

    func body(content: Content) -> some View {
        content.fullScreenCover(isPresented: .constant(agreedVersion != Agreement.version)) {
            BeforeYouStartView { agreedVersion = Agreement.version }
        }
    }
}

extension View {
    /// Show "Before you start" until the person agrees (once per Agreement.version).
    func beforeYouStart() -> some View { modifier(BeforeYouStartGate()) }
}

#Preview {
    BeforeYouStartView(onAgree: {})
}
