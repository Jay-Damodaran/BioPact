import SwiftUI

/// Account: greeting, Pact Pass, then grouped rows (pacts, rewards, account settings).
struct AccountView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    BrandMark().padding(.top, 70)
                    DisplayTitle("Hey \(model.displayName)", size: 52).padding(.top, 10)

                    NavigationLink(value: AccountRoute.pass) { passCard }
                        .buttonStyle(.plain)
                        .padding(.top, 22)

                    group("Pacts") {
                        link(.history, "Pact history", "See past pacts, places and summaries.")
                    }
                    group("Rewards") {
                        link(.wallet, "Rewards wallet", "Open surprise rewards and use coupons.")
                        link(.saved, "Saved goals", "Goals you've saved for later.")
                    }
                    group("Account") {
                        link(.privacy, "Privacy and sharing", "Choose what pact members can see.")
                        link(.wristband, "Wristband", "Your SensorBio data and how it's used.")
                        link(.server, "Server", model.useLiveData ? "Live data from the BioPact server." : "Using demo data.")
                    }
                }
                .padding(.horizontal, Metrics.side)
                .padding(.bottom, Metrics.tabBarClearance)
            }
            .scrollIndicators(.hidden)
            .background(Color.white)
            .navigationDestination(for: AccountRoute.self) { route in
                switch route {
                case .pass: PactPassView()
                case .history: PactHistoryView()
                case .wallet: WalletView()
                case .saved: SavedGoalsView()
                case .privacy: PrivacyView()
                case .wristband: WristbandView()
                case .server: ServerSettingsView()
                }
            }
            .hiddenNavigationBar()
        }
    }

    private var passCard: some View {
        HStack(spacing: 18) {
            VStack(alignment: .leading, spacing: 8) {
                Text("View Pact Pass").font(.system(size: 22, weight: .semibold))
                Text("Show this code so friends can add you to a pact faster.")
                    .font(.system(size: 18))
                    .foregroundStyle(Palette.secondary)
                    .multilineTextAlignment(.leading)
            }
            Spacer()
            QRCodeView(text: "biopact://friend/\(model.displayName)")
                .frame(width: 92, height: 92)
        }
        .foregroundStyle(Palette.ink)
        .padding(24)
        .card(radius: 26, stroke: Palette.hairline, shadow: false)
    }

    private func group<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            DisplayTitle(title, size: 44)
            content()
        }
        .padding(.top, 54)
    }

    private func link(_ route: AccountRoute, _ title: String, _ subtitle: String) -> some View {
        NavigationLink(value: route) { ChevronRow(title: title, subtitle: subtitle) }
            .buttonStyle(.plain)
    }
}

enum AccountRoute: Hashable { case pass, history, wallet, saved, privacy, wristband, server }

struct PactPassView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(spacing: 26) {
            DisplayTitle("Pact Pass", size: 40)
            QRCodeView(text: "biopact://friend/\(model.displayName)")
                .frame(width: 240, height: 240)
                .padding(20)
                .card(radius: 24, stroke: Palette.hairline, shadow: false)
            Text("Friends scan this to add you to their pact.")
                .font(.system(size: 18)).foregroundStyle(Palette.secondary)
            Spacer()
        }
        .padding(Metrics.side)
        .padding(.top, 30)
        .frame(maxWidth: .infinity)
        .background(Color.white)
        .inlineTitle("Pact Pass")
    }
}

struct PactHistoryView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                DisplayTitle("Pact history", size: 38)
                ForEach(model.pacts) { pact in
                    PactSummaryCard(pact: pact).frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .inlineTitle("History")
    }
}

struct SavedGoalsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                DisplayTitle("Saved goals", size: 38).padding(.horizontal, Metrics.side)
                let saved = model.goals.filter { model.savedGoalIDs.contains($0.id) }
                if saved.isEmpty {
                    Text("Tap the heart on a goal to save it.")
                        .font(.system(size: 18)).foregroundStyle(Palette.secondary)
                        .padding(.horizontal, Metrics.side)
                }
                LazyVGrid(columns: Layout.goalGrid, spacing: 22) {
                    ForEach(saved) { goal in
                        NavigationLink(value: goal) { GoalTile(goal: goal) }.buttonStyle(.plain)
                    }
                }
            }
            .padding(.vertical, Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .navigationDestination(for: Goal.self) { GoalDetailView(goal: $0) }
        .inlineTitle("Saved")
    }
}

struct PrivacyView: View {
    @AppStorage("shareProgress") private var shareProgress = true
    @AppStorage("shareNumbers") private var shareNumbers = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                DisplayTitle("Privacy and sharing", size: 38)
                Toggle(isOn: $shareProgress) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Share my progress").font(.system(size: 19, weight: .semibold))
                        Text("Pact members see your place and how much of the goal you've done.")
                            .font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    }
                }
                Toggle(isOn: $shareNumbers) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Share my numbers in races").font(.system(size: 19, weight: .semibold))
                        Text("Only for head-to-head pacts, like miles or steps. Heart rate, HRV and recovery are never shared.")
                            .font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    }
                }
            }
            .tint(Palette.red)
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .inlineTitle("Privacy")
    }
}

struct WristbandView: View {
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                DisplayTitle("Your wristband", size: 38)
                Text("BioPact reads your daily sleep, steps, workouts, recovery and heart-rate variability from SensorBio. Each goal is scored against your own normal.")
                    .font(.system(size: 18)).foregroundStyle(Palette.secondary)
                ChevronRow(title: "SensorBio", subtitle: "Connected through your organisation", icon: "applewatch")
                NavigationLink { BounceBackView() } label: {
                    ChevronRow(title: "Live heart rate", subtitle: "Pair your wristband with the SensorBio SDK.", icon: "waveform.path.ecg")
                }
                .buttonStyle(.plain)
                ChevronRow(title: "What we never share", subtitle: "Raw heart rate, HRV and recovery stay private.",
                           icon: "lock", showsDivider: false)
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .inlineTitle("Wristband")
    }
}

/// Live data or demo data, the server address, and logging in.
struct ServerSettingsView: View {
    @Environment(AppModel.self) private var model
    @State private var address = ""
    @State private var demo: DemoAccountsDTO?
    @State private var email = ""
    @State private var password = ""
    @State private var working = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                DisplayTitle("Server", size: 38)
                Toggle(isOn: Binding(get: { model.useLiveData }, set: { on in
                    model.setServerURL(address)
                    model.setLiveData(on)
                    if on { Task { await model.refresh() } }
                })) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Use live data").font(.system(size: 19, weight: .semibold))
                        Text("Off: the app shows demo data and needs no server.")
                            .font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    }
                }
                .tint(Palette.red)

                VStack(alignment: .leading, spacing: 8) {
                    Text("Server address").font(.system(size: 17, weight: .semibold))
                    field("http://127.0.0.1:8000", text: $address).urlKeyboard()
                        .onSubmit { model.setServerURL(address) }
                    Text("Simulator: 127.0.0.1 reaches the server on the same Mac. Real iPhone: use the Mac's name.local or Wi-Fi address, and start the server with --host 0.0.0.0.")
                        .font(.system(size: 15)).foregroundStyle(Palette.secondary)
                }

                if model.useLiveData {
                    if let notice = model.notice { NoticeBanner(text: notice) }
                    loginForm
                    demoPeople
                    PillButton(title: "Log out", style: .outline) { Task { await model.logOut() } }
                } else if let notice = model.notice {
                    NoticeBanner(text: notice)
                }
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .onAppear { address = model.serverURL }
        .onDisappear { model.setServerURL(address) }
        .inlineTitle("Server")
    }

    private var loginForm: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Log in").font(.system(size: 20, weight: .semibold))
            if model.displayName != "there" {
                Text("Logged in as \(model.displayName).")
                    .font(.system(size: 16)).foregroundStyle(Palette.secondary)
            }
            field("Email", text: $email).emailKeyboard()
            SecureField("Password", text: $password)
                .textFieldStyle(.plain)
                .font(.system(size: 18))
                .padding(14)
                .card(radius: 12, stroke: Palette.hairline, shadow: false)
            PillButton(title: working ? "Logging in…" : "Log in", fullWidth: true) {
                logIn(email, password)
            }
            .disabled(working || email.isEmpty || password.isEmpty)
            .opacity(email.isEmpty || password.isEmpty ? 0.5 : 1)
        }
    }

    @ViewBuilder private var demoPeople: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Demo people").font(.system(size: 20, weight: .semibold))
            if let demo {
                ForEach(demo.emails, id: \.self) { address in
                    Button { logIn(address, demo.password) } label: {
                        ChevronRow(title: Self.name(of: address), subtitle: address, titleSize: 18)
                    }
                    .buttonStyle(.plain)
                }
            } else {
                Text("Works when the server runs with DEMO_MODE=true.")
                    .font(.system(size: 15)).foregroundStyle(Palette.secondary)
                PillButton(title: "Show demo people", style: .outline) {
                    model.setServerURL(address)
                    Task { demo = await model.demoAccounts() }
                }
            }
        }
    }

    private func field(_ placeholder: String, text: Binding<String>) -> some View {
        TextField(placeholder, text: text)
            .textFieldStyle(.plain)
            .font(.system(size: 18))
            .padding(14)
            .card(radius: 12, stroke: Palette.hairline, shadow: false)
    }

    private func logIn(_ email: String, _ password: String) {
        model.setServerURL(address)
        working = true
        Task {
            if await model.logIn(email: email, password: password) { self.password = "" }
            working = false
        }
    }

    /// "maya@demo.biopact" → "Maya"
    static func name(of email: String) -> String {
        (email.split(separator: "@").first.map(String.init) ?? email).capitalized
    }
}
