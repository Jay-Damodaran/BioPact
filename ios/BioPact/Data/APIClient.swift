import Foundation

/// Talks to the BioPact FastAPI server (main.py). The login is a session cookie, which
/// URLSession keeps automatically. Health data is never logged here.
struct APIClient {
    let baseURL: URL

    enum APIError: LocalizedError {
        case badURL
        case status(Int, String)

        var errorDescription: String? {
            switch self {
            case .badURL: return "The server address isn't valid."
            case let .status(code, detail): return detail.isEmpty ? "The server said \(code)." : detail
            }
        }
    }

    private static let session: URLSession = {
        let config = URLSessionConfiguration.default
        config.httpCookieStorage = .shared
        config.httpShouldSetCookies = true
        config.timeoutIntervalForRequest = 10
        return URLSession(configuration: config)
    }()

    private static let decoder: JSONDecoder = {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }()

    private static let encoder: JSONEncoder = {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return encoder
    }()

    struct Empty: Encodable {}

    func get<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        try await send(path, method: "GET", body: nil)
    }

    func post<T: Decodable, B: Encodable>(_ path: String, body: B, as type: T.Type = T.self) async throws -> T {
        try await send(path, method: "POST", body: try Self.encoder.encode(body))
    }

    func delete<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        try await send(path, method: "DELETE", body: nil)
    }

    private func send<T: Decodable>(_ path: String, method: String, body: Data?) async throws -> T {
        guard let url = URL(string: path, relativeTo: baseURL) else { throw APIError.badURL }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, response) = try await Self.session.data(for: request)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(code) else {
            let detail = (try? Self.decoder.decode(ErrorDTO.self, from: data))?.detail ?? ""
            throw APIError.status(code, detail)
        }
        return try Self.decoder.decode(T.self, from: data)
    }
}

// MARK: - Shapes the server sends (only the fields the app uses)

struct ErrorDTO: Decodable { let detail: String? }
struct OkDTO: Decodable { let ok: Bool }

/// Demo mode only: the demo people's emails and their shared password.
struct DemoAccountsDTO: Decodable {
    let emails: [String]
    let password: String
}

struct MeDTO: Decodable {
    let id: Int
    let displayName: String
    let demoMode: Bool?
}

/// A friend-invite code for a pact that hasn't started (POST /pacts/{id}/invites).
struct InviteDTO: Decodable {
    let code: String
    let expiresAt: String
}

/// What a code leads to, before joining (GET /invites/{code}).
struct InvitePreviewDTO: Decodable {
    let id: Int
    let title: String
    let summary: String
    let startDate: String
    let endDate: String
    let memberCount: Int
    let maxMembers: Int?
    let memberNames: [String]
}

/// A goal this person is waiting to be matched on (GET /match/queue).
struct MatchQueueDTO: Decodable, Identifiable {
    let goalRuleId: Int
    let title: String
    let waitingCount: Int
    let needed: Int

    var id: Int { goalRuleId }
}

struct QueueBody: Encodable { let goalRuleId: Int }

struct PactDTO: Decodable {
    struct MemberDTO: Decodable {
        let userId: Int
        let displayName: String
        let isMe: Bool
        let place: Int?
        let points: Double?
    }

    struct RewardDTO: Decodable {
        struct OfferDTO: Decodable { let sponsor: String?; let title: String? }
        let kind: String
        let hidden: Bool
        let offer: OfferDTO?
    }

    let id: Int
    let title: String
    let summary: String
    let category: String?
    let mode: String
    let rankingMode: String?
    let endDate: String
    let startDate: String?
    let canInvite: Bool?
    let status: String?
    let members: [MemberDTO]
    let reward: RewardDTO
}

struct RuleDTO: Decodable {
    let status: String
    let category: String
    let title: String
    let summary: String
    let userMessage: String
}

struct CompileResultDTO: Decodable {
    let ruleId: Int?
    let rule: RuleDTO
    let userApproved: Bool?
}

struct WalletEntryDTO: Decodable {
    struct OfferDTO: Decodable {
        let sponsor: String
        let title: String
        let discountText: String
    }

    let id: Int
    let rewardType: String
    let revealed: Bool
    let redeemed: Bool
    let offer: OfferDTO?
    let code: String?
}

struct CompileBody: Encodable { let goalText: String; let research: Bool }
struct LoginBody: Encodable { let email: String; let password: String }

/// A single-use SensorBio SDK token from our server (POST /sdk/token), for one SDK sign-in.
struct SDKTokenDTO: Decodable {
    let sdkToken: String
    let organizationId: String
    let sdkUserId: String
}
struct CreatePactBody: Encodable {
    let goalRuleId: Int
    let mode: String
    let rankingMode: String
    let rewardIsSurprise: Bool
}

// MARK: - Converting server shapes into the app's models

extension Pact {
    init(_ dto: PactDTO) {
        // Bars are relative to the group. "Beat your normal" points can be negative,
        // so scale from the lowest score to the best one rather than from zero.
        let scores = dto.members.compactMap(\.points)
        let best = scores.max() ?? 0
        let low = min(0, scores.min() ?? 0)
        func progress(_ points: Double?) -> Double {
            guard let points, best > low else { return 0 }
            return max(0.04, (points - low) / (best - low))
        }
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        self.init(
            id: dto.id, title: dto.title, summary: dto.summary, category: GoalCategory(api: dto.category),
            mode: dto.mode.capitalized, ranking: RankingMode(rawValue: dto.rankingMode ?? "") ?? .completion,
            endDate: formatter.date(from: dto.endDate) ?? Date(),
            members: dto.members.map {
                Member(id: $0.userId, name: $0.isMe ? "You" : $0.displayName, place: $0.place,
                       progress: progress($0.points), isMe: $0.isMe)
            },
            rewardTitle: dto.reward.hidden ? "Surprise reward" : (dto.reward.offer?.title ?? "Surprise reward"),
            rewardHidden: dto.reward.hidden,
            ended: dto.status == "ended",
            startDate: dto.startDate.flatMap { formatter.date(from: $0) },
            notStarted: dto.status == "open",
            canInvite: dto.canInvite ?? false)
    }
}

extension Coupon {
    init(_ dto: WalletEntryDTO) {
        self.init(id: dto.id, sponsor: dto.offer?.sponsor ?? "Sponsor", title: dto.offer?.title ?? "Surprise reward",
                  discount: dto.offer?.discountText ?? "", code: dto.code, revealed: dto.revealed,
                  redeemed: dto.redeemed, surprise: dto.rewardType == "surprise")
    }
}
