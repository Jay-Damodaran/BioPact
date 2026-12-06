import SwiftUI

enum GoalCategory: String, CaseIterable, Identifiable, Codable {
    case sleep, movement, recovery, stress

    var id: String { rawValue }
    var label: String { rawValue.capitalized }

    var symbol: String {
        switch self {
        case .sleep: return "moon.stars"
        case .movement: return "figure.run"
        case .recovery: return "heart.circle"
        case .stress: return "leaf"
        }
    }

    /// Artwork colours for goal tiles.
    var gradient: [Color] {
        switch self {
        case .sleep: return [Color(hex: 0x23264F), Color(hex: 0x5A5FA6)]
        case .movement: return [Color(hex: 0xF4504A), Color(hex: 0xF29A5C)]
        case .recovery: return [Color(hex: 0x1E5E58), Color(hex: 0x5FAF98)]
        case .stress: return [Color(hex: 0x5E4C80), Color(hex: 0xB7A3D8)]
        }
    }

    init(api value: String?) {
        self = GoalCategory(rawValue: value ?? "") ?? .movement
    }
}

/// How first place is decided. The pact creator picks one.
enum RankingMode: String, CaseIterable, Identifiable {
    case completion, improvement, raw

    var id: String { rawValue }

    var label: String {
        switch self {
        case .completion: return "Most of the goal done"
        case .improvement: return "Biggest improvement"
        case .raw: return "Best numbers"
        }
    }

    var detail: String {
        switch self {
        case .completion: return "Whoever completes the most of the goal wins."
        case .improvement: return "Whoever improves most against their own normal wins, so a beginner can beat an athlete."
        case .raw: return "Whoever has the best actual numbers wins."
        }
    }

    var symbol: String {
        switch self {
        case .completion: return "checkmark.seal"
        case .improvement: return "chart.line.uptrend.xyaxis"
        case .raw: return "flag.checkered"
        }
    }
}

struct Goal: Identifiable, Hashable {
    let id: Int  // GoalRule id on the server; demo goals use small numbers
    var title: String
    var summary: String
    var category: GoalCategory
    var symbol: String? = nil
    var schedule: String = "5 of 7 days"
}

struct Member: Identifiable, Hashable {
    let id: Int
    var name: String
    var place: Int?
    var progress: Double  // 0...1, share of the goal (never a raw health value)
    var isMe: Bool
}

struct Pact: Identifiable, Hashable {
    let id: Int
    var title: String
    var summary: String
    var category: GoalCategory
    var mode: String  // Friends, Solo, Matched
    var ranking: RankingMode
    var endDate: Date
    var members: [Member]
    var rewardTitle: String
    var rewardHidden: Bool
    var ended = false
    var startDate: Date? = nil
    var notStarted = false   // a friends pact waiting for its start date (status "open")
    var canInvite = false    // the server will make invite codes for it

    /// "starts Mon", "ends in 3 days", "ends today" or "ended".
    var timeLeftText: String {
        if ended { return "ended" }
        if notStarted, let startDate {
            let formatter = DateFormatter()
            formatter.dateFormat = Calendar.current.isDateInTomorrow(startDate) ? "'tomorrow'" : "EEE d MMM"
            return "starts \(formatter.string(from: startDate))"
        }
        if daysLeft <= 0 { return "ends today" }
        return "ends in \(daysLeft) \(daysLeft == 1 ? "day" : "days")"
    }

    var me: Member? { members.first { $0.isMe } }
    var leader: Member? { members.filter { $0.place == 1 }.max { $0.progress < $1.progress } }

    var daysLeft: Int {
        let days = Calendar.current.dateComponents([.day], from: Calendar.current.startOfDay(for: Date()),
                                                   to: Calendar.current.startOfDay(for: endDate)).day ?? 0
        return max(0, days)
    }

    /// Roughly how many more good days it takes to catch first place (0 when you're in first).
    var goodDaysToFirst: Int {
        guard let me, let leader, me.place != 1 else { return 0 }
        return max(1, Int(((leader.progress - me.progress) * 7).rounded(.up)))
    }

    /// Filled segments for JOINED · TOP 3 · FIRST.
    var standingSegments: Int {
        guard let place = me?.place else { return 1 }
        if place == 1 { return 3 }
        return place <= 3 ? 2 : 1
    }

    var inviteLink: String { "biopact://pact/\(id)" }
}

struct Coupon: Identifiable, Hashable {
    let id: Int
    var sponsor: String
    var title: String
    var discount: String
    var code: String?
    var revealed: Bool
    var redeemed: Bool
    var surprise: Bool
}

struct Benefit: Identifiable {
    var id: String { title }
    let symbol: String
    let title: String
    let subtitle: String
}

/// The result of turning a typed goal into a rule.
struct CompiledGoal: Identifiable {
    let id = UUID()
    var ruleId: Int?
    var title: String
    var summary: String
    var category: GoalCategory
    var status: String  // ok, unsafe_softened, not_measurable, unsafe_refused
    var message: String
    var isDemo: Bool

    var trackable: Bool { status == "ok" || status == "unsafe_softened" }
}

extension Array where Element == Goal {
    /// Round-robin across categories (sleep, movement, recovery, stress, sleep, ...).
    var mixedCategories: [Goal] {
        var queues = GoalCategory.allCases.map { category in self.filter { $0.category == category } }
        var out: [Goal] = []
        while queues.contains(where: { !$0.isEmpty }) {
            for i in queues.indices where !queues[i].isEmpty { out.append(queues[i].removeFirst()) }
        }
        return out
    }
}

enum SampleData {
    static let goals: [Goal] = [
        Goal(id: 1, title: "Consistent sleep schedule", summary: "Your sleep midpoint lands within 45 minutes of your normal.", category: .sleep, symbol: "bed.double"),
        Goal(id: 2, title: "Seven to nine hours", summary: "You sleep between 7 and 9 hours.", category: .sleep, symbol: "moon.zzz"),
        Goal(id: 3, title: "In bed by midnight", summary: "You fall asleep by midnight.", category: .sleep, symbol: "clock"),
        Goal(id: 4, title: "Steady wake-up time", summary: "You wake up within 45 minutes of your normal time.", category: .sleep, symbol: "sunrise"),
        Goal(id: 5, title: "Beat your normal steps", summary: "You walk at least 10% more steps than your normal.", category: .movement, symbol: "figure.walk"),
        Goal(id: 6, title: "Three workouts a week", summary: "You record at least one workout, and low-recovery rest days are excused.", category: .movement, symbol: "dumbbell", schedule: "3 of 7 days"),
        Goal(id: 7, title: "Better recovery", summary: "Your recovery score is at least 5% above your normal.", category: .recovery, schedule: "4 of 7 days"),
        Goal(id: 8, title: "Bounce back from stress", summary: "Your resting heart-rate variability is at or above your normal.", category: .stress, symbol: "waveform.path.ecg", schedule: "4 of 7 days"),
        Goal(id: 9, title: "More deep sleep", summary: "Your deep sleep is at least 10% above your normal.", category: .sleep, symbol: "sparkles", schedule: "4 of 7 days"),
        Goal(id: 10, title: "Meditate most days", summary: "You meditate for at least 5 minutes.", category: .stress, symbol: "brain.head.profile"),
        Goal(id: 11, title: "Three runs a week", summary: "You record at least one run, and low-recovery rest days are excused.", category: .movement, schedule: "3 of 7 days"),
    ]

    static let pacts: [Pact] = [
        Pact(id: 101, title: "Bedtime Crew", summary: goals[0].summary, category: .sleep, mode: "Friends",
             ranking: .improvement, endDate: Date().addingTimeInterval(3 * 86_400),
             members: [
                Member(id: 2, name: "Sam", place: 1, progress: 0.86, isMe: false),
                Member(id: 1, name: "You", place: 2, progress: 0.71, isMe: true),
                Member(id: 3, name: "Priya", place: 3, progress: 0.64, isMe: false),
                Member(id: 4, name: "Leo", place: 4, progress: 0.41, isMe: false),
             ],
             rewardTitle: "Surprise reward", rewardHidden: true),
        Pact(id: 102, title: "Step It Up", summary: goals[4].summary, category: .movement, mode: "Matched",
             ranking: .completion, endDate: Date().addingTimeInterval(5 * 86_400),
             members: [
                Member(id: 1, name: "You", place: 1, progress: 0.92, isMe: true),
                Member(id: 5, name: "Ava", place: 2, progress: 0.80, isMe: false),
                Member(id: 6, name: "Noah", place: 3, progress: 0.57, isMe: false),
             ],
             rewardTitle: "15% off a band upgrade", rewardHidden: false),
    ]

    static let coupons: [Coupon] = [
        Coupon(id: 1, sponsor: "SensorBio", title: "Band upgrade discount", discount: "15% off (demo)",
               code: "SB-7KQ2-M9TX", revealed: true, redeemed: false, surprise: false),
        Coupon(id: 2, sponsor: "Placeholder Sleep Co.", title: "Sleep mask and earplugs", discount: "20% off (demo)",
               code: "SLEEP-4HJD-82PQ", revealed: false, redeemed: false, surprise: true),
    ]

    static let benefits: [Benefit] = [
        Benefit(symbol: "gift", title: "Surprise rewards", subtitle: "Win first place, then open your reward."),
        Benefit(symbol: "person.2", title: "Friend rewards", subtitle: "Your crew picks the prize."),
        Benefit(symbol: "bed.double", title: "Rest days count", subtitle: "Low recovery? A missed workout is excused."),
        Benefit(symbol: "scalemass", title: "Fair for everyone", subtitle: "Scored against your own normal."),
    ]

    static let cheers = ["You've got this", "Nice streak!", "Rest up tonight", "Proud of you", "Catch me if you can", "Big day tomorrow"]

    static let examples = ["Go to bed at the same time every night", "Run twice a week",
                           "Walk more than I usually do", "Meditate for 10 minutes a day"]
}
