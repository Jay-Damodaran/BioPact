import SwiftUI

/// Log in: email and password, or tap a demo person when the server runs in demo mode.
/// Logging in turns live data on; the server address lives in Developer settings.
struct LoginView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var email = ""
    @State private var password = ""
    @State private var working = false
    @State private var error: String?
    @State private var demo: DemoAccountsDTO?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    BrandMark()
                    DisplayTitle("Log in", size: 44)
                    Text("See your pacts, leaderboards and rewards.")
                        .font(.system(size: 18))
                        .foregroundStyle(Palette.secondary)
                        .padding(.bottom, 6)

                    TextField("Email", text: $email)
                        .textFieldStyle(.plain)
                        .emailKeyboard()
                        .font(.system(size: 18))
                        .padding(16)
                        .card(radius: 14, stroke: Palette.hairline, shadow: false)
                    SecureField("Password", text: $password)
                        .textFieldStyle(.plain)
                        .font(.system(size: 18))
                        .padding(16)
                        .card(radius: 14, stroke: Palette.hairline, shadow: false)
                        .onSubmit { logIn(email, password) }

                    PillButton(title: working ? "Logging in…" : "Log in", fullWidth: true) {
                        logIn(email, password)
                    }
                    .disabled(working || email.isEmpty || password.isEmpty)
                    .opacity(email.isEmpty || password.isEmpty ? 0.5 : 1)

                    if let error { NoticeBanner(text: error) }

                    if let demo {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("Demo people").font(.system(size: 20, weight: .semibold))
                            Text("Tap one to log in. Their data is simulated.")
                                .font(.system(size: 15)).foregroundStyle(Palette.secondary)
                            ForEach(demo.emails, id: \.self) { address in
                                Button { logIn(address, demo.password) } label: {
                                    ChevronRow(title: Self.name(of: address), subtitle: address, titleSize: 18)
                                }
                                .buttonStyle(.plain)
                                .disabled(working)
                            }
                        }
                        .padding(.top, 14)
                    }

                    NavigationLink { DeveloperSettingsView() } label: {
                        Text("Server: \(model.serverURL)")
                            .font(.system(size: 14))
                            .foregroundStyle(Palette.secondary)
                            .underline()
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 18)
                }
                .foregroundStyle(Palette.ink)
                .padding(Metrics.side)
                .padding(.top, 8)
            }
            .scrollIndicators(.hidden)
            .background(Color.white)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Not now") { dismiss() }.foregroundStyle(Palette.ink)
                }
            }
            .task(id: model.serverURL) { demo = await model.demoAccounts(quiet: true) }
        }
        .presentationDetents([.large])
        .preferredColorScheme(.light)
    }

    private func logIn(_ email: String, _ password: String) {
        guard !working else { return }
        working = true
        error = nil
        Task {
            if await model.logIn(email: email, password: password) {
                dismiss()
            } else {
                error = model.notice
            }
            working = false
        }
    }

    /// "maya@demo.biopact" → "Maya"
    static func name(of email: String) -> String {
        (email.split(separator: "@").first.map(String.init) ?? email).capitalized
    }
}
