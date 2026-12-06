import Foundation
import Observation

/// App-wide state. Starts with demo data so every screen works without a server;
/// with live data on, it loads from the BioPact backend and falls back to the demo
/// data (with a notice) if the server can't be reached.
@MainActor
@Observable
final class AppModel {
    private(set) var useLiveData: Bool
    private(set) var serverURL: String

    var displayName = "there"
    var loggedIn = false  // the server answered /auth/me for this session

    /// "Maya (demo)" → "Maya", for greetings.
    var firstName: String { displayName.split(separator: " ").first.map(String.init) ?? displayName }
    var pacts: [Pact] = SampleData.pacts
    var goals: [Goal] = SampleData.goals
    var coupons: [Coupon] = SampleData.coupons
    var savedGoalIDs: Set<Int> = [1, 5]
    var selectedPactID: Int?  // the pact the Pact tab shows; nil = the first one
    var notice: String?
    var isLoading = false

    init() {
        let defaults = UserDefaults.standard
        useLiveData = defaults.bool(forKey: "useLiveData")
        serverURL = defaults.string(forKey: "serverURL") ?? "http://127.0.0.1:8000"
    }

    private var api: APIClient {
        APIClient(baseURL: URL(string: serverURL) ?? URL(string: "http://127.0.0.1:8000")!)
    }

    // MARK: Settings

    func setLiveData(_ on: Bool) {
        useLiveData = on
        UserDefaults.standard.set(on, forKey: "useLiveData")
        if !on { loadDemoData() }
    }

    func setServerURL(_ text: String) {
        serverURL = text.trimmingCharacters(in: .whitespacesAndNewlines)
        UserDefaults.standard.set(serverURL, forKey: "serverURL")
    }

    func loadDemoData() {
        loggedIn = false
        displayName = "there"
        pacts = SampleData.pacts
        goals = SampleData.goals
        coupons = SampleData.coupons
        notice = nil
    }

    // MARK: Loading

    func refresh() async {
        guard useLiveData else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            let me: MeDTO = try await api.get("/auth/me")
            displayName = me.displayName
            loggedIn = true
            let livePacts: [PactDTO] = try await api.get("/pacts/mine")
            pacts = livePacts.map(Pact.init)
            let saved: [CompileResultDTO] = try await api.get("/goals?approved_only=true")
            let liveGoals = saved.compactMap { item -> Goal? in
                guard let id = item.ruleId else { return nil }
                return Goal(id: id, title: item.rule.title, summary: item.rule.summary,
                            category: GoalCategory(api: item.rule.category))
            }
            if !liveGoals.isEmpty { goals = liveGoals }
            let wallet: [WalletEntryDTO] = try await api.get("/coupons/wallet")
            coupons = wallet.map(Coupon.init)
            notice = nil
        } catch APIClient.APIError.status(401, _) {
            loggedIn = false
            notice = "Log in on the Account tab to see your pacts."
        } catch {
            notice = "Showing demo data: \(error.localizedDescription)"
        }
    }

    /// Demo mode only: the server lists its demo people and their shared password.
    /// `quiet` skips the notice (the login screen just hides the list when there is none).
    func demoAccounts(quiet: Bool = false) async -> DemoAccountsDTO? {
        do {
            return try await api.get("/auth/demo-accounts")
        } catch APIClient.APIError.status(404, _) {
            if !quiet { notice = "The server isn't in demo mode, so log in with your own email and password." }
        } catch {
            if !quiet { notice = "Couldn't reach the server: \(error.localizedDescription)" }
        }
        return nil
    }

    /// Email and password login; the server keeps the session in a cookie. Logging in turns
    /// live data on, so there's no separate switch to find first.
    @discardableResult
    func logIn(email: String, password: String) async -> Bool {
        let wasLive = useLiveData
        do {
            let _: MeDTO = try await api.post("/auth/login", body: LoginBody(email: email, password: password))
            if !wasLive { setLiveData(true) }
            await refresh()
            return true
        } catch APIClient.APIError.status(_, let detail) {
            notice = detail.isEmpty ? "Couldn't log in." : detail
        } catch {
            notice = "Couldn't reach the server at \(serverURL). Check Developer settings. (\(error.localizedDescription))"
        }
        return false
    }

    /// A fresh single-use SensorBio SDK token for the logged-in person. Needs live data and a login,
    /// because the server only mints tokens for someone it knows.
    func sdkToken() async throws -> SDKTokenDTO {
        guard useLiveData, loggedIn else { throw SDKSignInError.needsLogin }
        do {
            return try await api.post("/sdk/token", body: APIClient.Empty())
        } catch APIClient.APIError.status(401, _) {
            throw SDKSignInError.needsLogin
        }
    }

    func logOut() async {
        let _: OkDTO? = try? await api.post("/auth/logout", body: APIClient.Empty())
        loadDemoData()
        notice = "Logged out."
    }

    // MARK: Goals

    func compile(_ text: String) async -> CompiledGoal {
        if useLiveData {
            do {
                let result: CompileResultDTO = try await api.post(
                    "/goals/compile", body: CompileBody(goalText: text, research: false))
                return CompiledGoal(ruleId: result.ruleId, title: result.rule.title, summary: result.rule.summary,
                                    category: GoalCategory(api: result.rule.category), status: result.rule.status,
                                    message: result.rule.userMessage, isDemo: false)
            } catch {
                notice = "The goal assistant is unavailable, so this is a demo answer."
            }
        }
        return Self.demoCompile(text)
    }

    func approve(_ goal: CompiledGoal) async {
        guard goal.trackable else { return }
        if useLiveData, let id = goal.ruleId {
            do {
                let _: CompileResultDTO = try await api.post("/goals/\(id)/approve", body: APIClient.Empty())
                await refresh()
                savedGoalIDs.insert(id)
                return
            } catch {
                notice = "Couldn't save the goal: \(error.localizedDescription)"
            }
        }
        let id = (goals.map(\.id).max() ?? 0) + 1
        goals.insert(Goal(id: id, title: goal.title, summary: goal.summary, category: goal.category), at: 0)
        savedGoalIDs.insert(id)
    }

    func toggleSaved(_ goal: Goal) {
        if savedGoalIDs.contains(goal.id) { savedGoalIDs.remove(goal.id) } else { savedGoalIDs.insert(goal.id) }
    }

    // MARK: Pacts

    func startPact(goal: Goal, mode: String, ranking: RankingMode, surprise: Bool) async -> Bool {
        if useLiveData {
            do {
                let created: PactDTO = try await api.post("/pacts", body: CreatePactBody(
                    goalRuleId: goal.id, mode: mode.lowercased(), rankingMode: ranking.rawValue,
                    rewardIsSurprise: surprise))
                pacts.insert(Pact(created), at: 0)
                return true
            } catch {
                notice = "Couldn't create the pact: \(error.localizedDescription)"
                return false
            }
        }
        let pact = Pact(id: (pacts.map(\.id).max() ?? 100) + 1, title: goal.title, summary: goal.summary,
                        category: goal.category, mode: mode, ranking: ranking,
                        endDate: Date().addingTimeInterval(7 * 86_400),
                        members: [Member(id: 1, name: "You", place: 1, progress: 0, isMe: true)],
                        rewardTitle: surprise ? "Surprise reward" : "Sponsor reward", rewardHidden: surprise)
        pacts.insert(pact, at: 0)
        return true
    }

    // MARK: Rewards

    func reveal(_ coupon: Coupon) async {
        if useLiveData {
            do {
                let entry: WalletEntryDTO = try await api.post("/coupons/\(coupon.id)/reveal", body: APIClient.Empty())
                replace(Coupon(entry))
                return
            } catch {
                notice = "Couldn't open the reward: \(error.localizedDescription)"
            }
        }
        var opened = coupon
        opened.revealed = true
        replace(opened)
    }

    func redeem(_ coupon: Coupon) async {
        if useLiveData {
            do {
                let entry: WalletEntryDTO = try await api.post("/coupons/\(coupon.id)/redeem", body: APIClient.Empty())
                replace(Coupon(entry))
                return
            } catch {
                notice = "Couldn't use the coupon: \(error.localizedDescription)"
            }
        }
        var used = coupon
        used.redeemed = true
        replace(used)
    }

    private func replace(_ coupon: Coupon) {
        if let index = coupons.firstIndex(where: { $0.id == coupon.id }) { coupons[index] = coupon }
    }

    // MARK: Demo answers (no server)

    static func demoCompile(_ text: String) -> CompiledGoal {
        let t = text.lowercased()
        func goal(_ title: String, _ summary: String, _ category: GoalCategory) -> CompiledGoal {
            CompiledGoal(ruleId: nil, title: title, summary: summary, category: category, status: "ok",
                         message: "", isDemo: true)
        }
        if ["lose", "diet", "calorie", "fast", "all-nighter", "all nighter"].contains(where: t.contains) {
            return CompiledGoal(ruleId: nil, title: "Not a BioPact goal", summary: "", category: .recovery,
                                status: "unsafe_refused",
                                message: "BioPact doesn't set eating, weight or sleep-cutting goals. Try a movement or sleep goal instead.",
                                isDemo: true)
        }
        if t.contains("water") || t.contains("read") || t.contains("screen") {
            return CompiledGoal(ruleId: nil, title: "Can't track this yet", summary: "", category: .recovery,
                                status: "not_measurable",
                                message: "The wristband can't measure that. A bedtime or steps goal is the closest thing it can track.",
                                isDemo: true)
        }
        if t.contains("run") { return goal("Two runs a week", "You record at least one run, and low-recovery rest days are excused.", .movement) }
        if t.contains("meditat") { return goal("Meditate daily", "You meditate for at least 10 minutes.", .stress) }
        if t.contains("wake") { return goal("Steady wake-up time", "You wake up within 45 minutes of your normal time.", .sleep) }
        if t.contains("bed") || t.contains("sleep") { return goal("Consistent bedtime", "You fall asleep within 45 minutes of your normal bedtime.", .sleep) }
        if t.contains("stress") || t.contains("calm") { return goal("Bounce back from stress", "Your resting heart-rate variability is at or above your normal.", .stress) }
        return goal("Beat your normal steps", "You walk at least 10% more steps than your normal.", .movement)
    }
}

enum SDKSignInError: LocalizedError {
    case needsLogin

    var errorDescription: String? {
        switch self {
        case .needsLogin: return "Log in first on the Account tab."
        }
    }
}
