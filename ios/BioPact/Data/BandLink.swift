import Foundation
import Observation
#if canImport(SensorBioSDK)
import Combine
import SensorBioSDK
#endif

/// A band found while pairing.
struct BandDevice: Identifiable, Hashable {
    let id: String
    let name: String
}

/// Where pairing stands, in the app's own words.
enum PairStep: Equatable {
    case idle
    case scanning([BandDevice])
    case connecting(String)
    case pressButton(String)
    case paired(String)
    case failed(String)

    var isOpen: Bool { self != .idle }
}

/// One heart-rate reading: seconds since the recording started, and beats per minute.
struct HRPoint: Hashable {
    let seconds: Double
    let bpm: Double
}

/// Bounce-back: how high heart rate went, how far it fell in the minute after its peak,
/// and how long it took to get back near where it started. Wellness numbers, not a diagnosis.
struct BounceBack: Equatable {
    let startBPM: Int
    let peakBPM: Int
    let dropIn60s: Int?        // nil until a full minute after the peak is recorded
    let secondsToSettle: Int?  // nil until heart rate is back within 5 bpm of the start

    /// A rise of less than this is "steady", not a stressful moment to bounce back from.
    static let minimumRise = 10

    var rose: Bool { peakBPM - startBPM >= Self.minimumRise }

    static func from(_ points: [HRPoint]) -> BounceBack? {
        guard points.count >= 5, let first = points.first,
              let peak = points.max(by: { $0.bpm < $1.bpm }) else { return nil }
        let opening = points.filter { $0.seconds - first.seconds <= 20 }.map(\.bpm).sorted()
        let start = opening[opening.count / 2]
        let afterPeak = points.filter { $0.seconds > peak.seconds }
        let minuteLater = afterPeak.first { $0.seconds - peak.seconds >= 60 }
        let settled = afterPeak.first { $0.bpm <= start + 5 }
        return BounceBack(
            startBPM: Int(start.rounded()),
            peakBPM: Int(peak.bpm.rounded()),
            dropIn60s: minuteLater.map { Int((peak.bpm - $0.bpm).rounded()) },
            secondsToSettle: settled.map { Int(($0.seconds - peak.seconds).rounded()) })
    }
}

/// The SensorBio mobile SDK, for the Bounce-back screen: sign in through our server's
/// single-use token, pair the wristband over Bluetooth, and record live heart rate.
/// Heart rate stays on the phone and in the person's SensorBio account; BioPact's server
/// never receives it, and nothing here logs it.
@MainActor
@Observable
final class BandLink {
    enum Phase: Equatable {
        case idle
        case recording(elapsed: Int)
        case finishing(String)
    }

    var signedIn = false
    var working = false
    var pairStep: PairStep = .idle
    var hasBand = false
    var connected = false
    var bandName: String?
    var battery: Int?
    var worn: Bool?
    var liveBPM: Int?
    var phase: Phase = .idle
    var canFinish = false  // the SDK's minimum time has passed and heart rate has arrived
    var points: [HRPoint] = []
    var message: String?

    var bounceBack: BounceBack? { BounceBack.from(points) }

    /// The recording runs at least this long before Stop is allowed (the SDK's minimum).
    static let minimumSeconds: TimeInterval = 30

    #if canImport(SensorBioSDK)
    var sdkAvailable: Bool { true }

    @ObservationIgnored private var subscriptions = Set<AnyCancellable>()
    @ObservationIgnored private var attached = false
    @ObservationIgnored private var recordingTask: Task<Void, Never>?

    /// Starts listening to the SDK. Called when the screen opens, never at launch,
    /// so `SB_SDK.environment` (set in BioPactApp.init) is in place first.
    func attach() {
        guard !attached else { return }
        attached = true
        let sdk = sensorBio
        sdk.$session.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.signedIn = $0 != nil }.store(in: &subscriptions)
        sdk.$pairingState.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.pairStep = Self.step($0) }.store(in: &subscriptions)
        sdk.$haveDevice.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.hasBand = $0 }.store(in: &subscriptions)
        sdk.$connected.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.connected = $0 }.store(in: &subscriptions)
        sdk.$pairedDevice.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.bandName = $0?.name }.store(in: &subscriptions)
        sdk.$batteryLevel.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.battery = $0 }.store(in: &subscriptions)
        sdk.$worn.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.worn = $0 }.store(in: &subscriptions)
        sdk.hr.receive(on: DispatchQueue.main)
            .sink { [weak self] sample in self?.liveBPM = sample.1 }.store(in: &subscriptions)
        sdk.$recordingHRSeries.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.points = Self.points($0) }.store(in: &subscriptions)
        sdk.$recordingState.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.phase = Self.phase($0) }.store(in: &subscriptions)
        sdk.$canFinalize.receive(on: DispatchQueue.main)
            .sink { [weak self] in self?.canFinish = $0 }.store(in: &subscriptions)
        Task { await sdk.hydrateSession() }
    }

    /// Signs this BioPact person in to SensorBio. `token` asks our server for a fresh
    /// single-use token (the org SDK key never reaches the phone).
    func signIn(token: () async throws -> SDKTokenDTO) async {
        attach()
        working = true
        message = nil
        defer { working = false }
        do {
            let minted = try await token()
            SB_SDK.sdkCredentials = SB_SDKCredentials(organizationId: minted.organizationId,
                                                      sdkToken: minted.sdkToken)
            let outcome = try await sensorBio.registerUser(userId: minted.sdkUserId)
            switch outcome {
            case .success:
                message = nil
            case .failure(let errorCode):
                message = "SensorBio sign-in failed (\(errorCode))."
                try? await sensorBio.signOut()
            @unknown default:
                message = "SensorBio sign-in didn't finish."
            }
        } catch {
            message = "Couldn't sign in to SensorBio: \(error.localizedDescription)"
        }
    }

    func beginPairing() {
        attach()
        message = nil
        sensorBio.beginPairing()
    }

    func select(_ device: BandDevice) { sensorBio.selectDevice(device.id) }

    func endPairing() { sensorBio.endPairing() }

    /// Starts a live recording. The SDK streams heart rate while it runs and saves the
    /// session to the person's SensorBio account when it finishes.
    func startRecording() {
        guard recordingTask == nil else { return }
        message = nil
        points = []
        recordingTask = Task { [weak self] in
            do {
                try await sensorBio.recordActivity(activityName: "BioPact bounce-back",
                                                   minDuration: Self.minimumSeconds)
            } catch is CancellationError {
            } catch {
                self?.message = "The recording stopped: \(error.localizedDescription)"
            }
            self?.recordingTask = nil
        }
    }

    func finishRecording() { sensorBio.finishCurrentRecording() }

    func cancelRecording() {
        sensorBio.cancelCurrentRecording()
        recordingTask?.cancel()
    }

    // MARK: SDK shapes -> app shapes

    private static func step(_ state: SB_PairingState?) -> PairStep {
        guard let state else { return .idle }
        switch state {
        case .scanning(let found): return .scanning(found.map { BandDevice(id: $0.id, name: $0.name) })
        case .connecting(let device): return .connecting(device.name)
        case .awaitingConfirmation(let device): return .pressButton(device.name)
        case .paired(let device): return .paired(device.name)
        case .failed(let reason): return .failed(Self.describe(reason))
        @unknown default: return .idle
        }
    }

    private static func describe(_ failure: SB_PairingFailure) -> String {
        switch failure {
        case .bluetoothOff: return "Bluetooth is off. Turn it on in Control Center, then try again."
        case .scanTimeout: return "No wristband found. Make sure it's charged and nearby, then try again."
        case .connectTimeout: return "Couldn't connect to the wristband. Move closer and try again."
        case .connectionLost: return "The wristband disconnected before pairing finished."
        case .notConfirmed: return "No button press. Try again and press the wristband's button when it blinks."
        case .deviceUnavailable: return "That wristband isn't nearby any more. Try again."
        @unknown default: return "Pairing didn't finish. Try again."
        }
    }

    private static func phase(_ state: SB_RecordingState) -> Phase {
        switch state {
        case .idle: return .idle
        case .recording(let elapsed, _): return .recording(elapsed: Int(elapsed))
        case .finalizing(let step):
            switch step {
            case .stoppingDevice: return .finishing("Stopping the wristband…")
            case .syncingDevice: return .finishing("Syncing from the wristband…")
            case .submitting: return .finishing("Saving to SensorBio…")
            @unknown default: return .finishing("Finishing…")
            }
        @unknown default: return .idle
        }
    }

    /// The SDK's series is ascending by timestamp; times are epoch milliseconds
    /// (seconds are handled too, in case).
    private static func points(_ series: [SB_TimeValuePoint]) -> [HRPoint] {
        guard let first = series.first else { return [] }
        let scale: Double = first.timestamp > 10_000_000_000 ? 1000 : 1
        return series
            .filter { $0.value >= 30 && $0.value <= 220 }
            .map { HRPoint(seconds: Double($0.timestamp - first.timestamp) / scale, bpm: Double($0.value)) }
    }

    #else
    // Builds without the SDK (the Mac preview renderer): the screen explains it's missing.
    var sdkAvailable: Bool { false }
    func attach() {}
    func signIn(token: () async throws -> SDKTokenDTO) async { message = Self.missing }
    func beginPairing() { message = Self.missing }
    func select(_ device: BandDevice) {}
    func endPairing() {}
    func startRecording() { message = Self.missing }
    func finishRecording() {}
    func cancelRecording() {}
    private static let missing = "This build doesn't include the SensorBio SDK."
    #endif
}
