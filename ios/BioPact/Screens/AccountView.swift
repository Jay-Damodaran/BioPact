import SwiftUI

/// Account: greeting and login, Pact Pass, grouped rows, and Developer settings at the bottom.
struct AccountView: View {
    @Environment(AppModel.self) private var model
    @State private var loggingIn = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    BrandMark().padding(.top, 70)
                    DisplayTitle("Hey \(model.loggedIn ? model.firstName : "there")", size: 52).padding(.top, 10)

                    if model.loggedIn {
                        HStack(spacing: 6) {
                            Text("Logged in").foregroundStyle(Palette.secondary)
                            Text("·").foregroundStyle(Palette.tertiary)
                            Button("Log out") { Task { await model.logOut() } }
                                .foregroundStyle(Palette.ink)
                                .buttonStyle(.plain)
                                .underline()
                        }
                        .font(.system(size: 17))
                        .padding(.top, 6)
                    } else {
                        loginCard.padding(.top, 22)
                    }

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
                    }
                    group("Developer", size: 30) {
                        link(.developer, "Server and data",
                             model.useLiveData ? "Live data from \(model.serverURL)" : "Sample data, no server")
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
                case .developer: DeveloperSettingsView()
                }
            }
            .hiddenNavigationBar()
            .sheet(isPresented: $loggingIn) { LoginView() }
        }
    }

    private var loginCard: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Log in to see your pacts").font(.system(size: 22, weight: .semibold))
            Text(model.useLiveData ? "Your pacts, places and rewards come from your BioPact account."
                                   : "You're looking at sample data. Log in to see your own pacts and rewards.")
                .font(.system(size: 17))
                .foregroundStyle(Palette.secondary)
            PillButton(title: "Log in", fullWidth: true) { loggingIn = true }
        }
        .foregroundStyle(Palette.ink)
        .padding(24)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(radius: 26, fill: Palette.blush.opacity(0.6), shadow: false)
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

    private func group<Content: View>(_ title: String, size: CGFloat = 44,
                                      @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            DisplayTitle(title, size: size)
            content()
        }
        .padding(.top, 54)
    }

    private func link(_ route: AccountRoute, _ title: String, _ subtitle: String) -> some View {
        NavigationLink(value: route) { ChevronRow(title: title, subtitle: subtitle) }
            .buttonStyle(.plain)
    }
}

enum AccountRoute: Hashable { case pass, history, wallet, saved, privacy, wristband, developer }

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

/// Developer settings: live data or sample data, and the server address. Logging in is on
/// the Account tab; this screen is only for pointing the app at a server.
struct DeveloperSettingsView: View {
    @Environment(AppModel.self) private var model
    @State private var address = ""

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                DisplayTitle("Developer", size: 38)
                Toggle(isOn: Binding(get: { model.useLiveData }, set: { on in
                    model.setServerURL(address)
                    model.setLiveData(on)
                    if on { Task { await model.refresh() } }
                })) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Use live data").font(.system(size: 19, weight: .semibold))
                        Text("Off: the app shows sample data and needs no server. Logging in turns this on.")
                            .font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    }
                }
                .tint(Palette.red)

                VStack(alignment: .leading, spacing: 8) {
                    Text("Server address").font(.system(size: 17, weight: .semibold))
                    TextField("http://127.0.0.1:8000", text: $address)
                        .textFieldStyle(.plain)
                        .urlKeyboard()
                        .font(.system(size: 18))
                        .padding(14)
                        .card(radius: 12, stroke: Palette.hairline, shadow: false)
                        .onSubmit { model.setServerURL(address) }
                    Text("Simulator: http://127.0.0.1:8000. Real iPhone: http://<Mac name>.local:8000 or the Mac's Wi-Fi address, with the server started with --host 0.0.0.0.")
                        .font(.system(size: 15)).foregroundStyle(Palette.secondary)
                }

                if let notice = model.notice { NoticeBanner(text: notice) }
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .onAppear { address = model.serverURL }
        .onDisappear { model.setServerURL(address) }
        .inlineTitle("Developer")
    }
}
