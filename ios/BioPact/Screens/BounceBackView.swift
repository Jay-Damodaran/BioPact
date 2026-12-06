import SwiftUI

/// Bounce-back, built on the SensorBio mobile SDK: sign in, pair the wristband, then record
/// live heart rate through a stressful moment and see how fast it comes back down.
struct BounceBackView: View {
    @Environment(AppModel.self) private var model
    @Environment(BandLink.self) private var band
    @State private var pairing = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                BrandMark(label: "Live · SensorBio SDK", symbol: "waveform.path.ecg")
                DisplayTitle("Bounce-back", size: 44)
                Text("Start before a stressful moment, like walking on stage. Your wristband streams your heart rate live, and BioPact shows how fast it comes back down afterwards.")
                    .font(.system(size: 18))
                    .foregroundStyle(Palette.secondary)

                if !band.sdkAvailable {
                    NoticeBanner(text: "This build doesn't include the SensorBio SDK.")
                }

                step(1, "Sign in to SensorBio", done: band.signedIn,
                     detail: band.signedIn ? "Signed in through BioPact." : "Uses your BioPact login. Needs live data on.") {
                    if !band.signedIn {
                        PillButton(title: band.working ? "Signing in…" : "Sign in", fullWidth: true) {
                            Task { await band.signIn(token: model.sdkToken) }
                        }
                        .disabled(band.working)
                    }
                }

                step(2, "Your wristband", done: band.hasBand, detail: bandDetail) {
                    if band.signedIn && !band.hasBand {
                        PillButton(title: "Pair wristband", fullWidth: true) {
                            band.beginPairing()
                            pairing = true
                        }
                    }
                }

                liveCard

                if let message = band.message { NoticeBanner(text: message) }

                Text("Your heart rate stays on your phone and in your SensorBio account. Pact members never see it.")
                    .font(.system(size: 15))
                    .foregroundStyle(Palette.secondary)
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .scrollIndicators(.hidden)
        .background(Color.white)
        .inlineTitle("Bounce-back")
        .onAppear { band.attach() }
        .sheet(isPresented: $pairing) { PairBandSheet() }
    }

    private var bandDetail: String {
        guard band.hasBand else { return "Pair your Sensor Bio wristband over Bluetooth." }
        var parts = [band.bandName ?? "Wristband", band.connected ? "connected" : "not connected"]
        if let battery = band.battery { parts.append("\(battery)% battery") }
        if band.worn == false { parts.append("not on your wrist") }
        return parts.joined(separator: " · ")
    }

    private func step<Actions: View>(_ number: Int, _ title: String, done: Bool, detail: String,
                                     @ViewBuilder actions: () -> Actions) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 14) {
                ZStack {
                    Circle().fill(done ? Palette.red : Palette.canvas).frame(width: 34, height: 34)
                    if done {
                        Image(systemName: "checkmark").font(.system(size: 15, weight: .bold)).foregroundStyle(.white)
                    } else {
                        Text("\(number)").font(.system(size: 16, weight: .semibold)).foregroundStyle(Palette.ink)
                    }
                }
                .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.system(size: 20, weight: .semibold))
                    Text(detail).font(.system(size: 16)).foregroundStyle(Palette.secondary)
                }
                Spacer(minLength: 0)
            }
            actions()
        }
        .foregroundStyle(Palette.ink)
        .padding(20)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(radius: 20, stroke: Palette.hairline, shadow: false)
        .accessibilityElement(children: .contain)
    }

    // MARK: Live heart rate

    private var liveCard: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .firstTextBaseline) {
                Text("Live heart rate").font(.system(size: 20, weight: .semibold))
                Spacer()
                if case .recording(let elapsed) = band.phase {
                    Label(Self.clock(elapsed), systemImage: "record.circle")
                        .font(.system(size: 15, weight: .medium, design: .monospaced))
                        .foregroundStyle(Palette.coral)
                }
            }
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(band.liveBPM.map(String.init) ?? "--")
                    .font(.system(size: 64, weight: .bold))
                    .monospacedDigit()
                Text("bpm").font(.system(size: 20, weight: .semibold)).foregroundStyle(Color.white.opacity(0.7))
            }
            .accessibilityElement(children: .combine)
            .accessibilityLabel(band.liveBPM.map { "\($0) beats per minute" } ?? "No heart rate yet")

            HeartRateChart(points: band.points)
                .frame(height: 140)

            recordingButtons
            if let result = band.bounceBack {
                resultView(result)
            }
        }
        .foregroundStyle(.white)
        .padding(22)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(radius: 22, fill: Palette.night, shadow: false)
    }

    @ViewBuilder private var recordingButtons: some View {
        switch band.phase {
        case .idle:
            PillButton(title: "Start recording", style: .light, fullWidth: true) { band.startRecording() }
                .disabled(!band.hasBand)
                .opacity(band.hasBand ? 1 : 0.5)
            if !band.hasBand {
                Text("Pair your wristband to start.").font(.system(size: 15)).foregroundStyle(Color.white.opacity(0.7))
            }
        case .recording:
            HStack(spacing: 10) {
                PillButton(title: "Stop", style: .light, fullWidth: true) { band.finishRecording() }
                    .disabled(!band.canFinish)
                    .opacity(band.canFinish ? 1 : 0.5)
                PillButton(title: "Cancel", style: .glass) { band.cancelRecording() }
            }
            if !band.canFinish {
                Text("Stop unlocks after \(Int(BandLink.minimumSeconds)) seconds of heart rate.")
                    .font(.system(size: 15)).foregroundStyle(Color.white.opacity(0.7))
            }
        case .finishing(let what):
            HStack(spacing: 10) {
                ProgressView().tint(.white)
                Text(what).font(.system(size: 16)).foregroundStyle(Color.white.opacity(0.85))
            }
        }
    }

    private func resultView(_ result: BounceBack) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Rectangle().fill(Palette.nightStroke).frame(height: 1)
            HStack(spacing: 0) {
                stat("Start", "\(result.startBPM)")
                stat("Peak", "\(result.peakBPM)")
                stat("1 min after peak", result.dropIn60s.map { "−\($0)" } ?? "…")
            }
            Text(summary(result))
                .font(.system(size: 16))
                .foregroundStyle(Color.white.opacity(0.85))
        }
    }

    private func stat(_ label: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value).font(.system(size: 26, weight: .bold)).monospacedDigit()
            Text(label).font(.system(size: 13)).foregroundStyle(Color.white.opacity(0.7))
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func summary(_ result: BounceBack) -> String {
        guard result.rose else { return "Your heart rate stayed steady. Keep recording through the stressful moment." }
        if let seconds = result.secondsToSettle {
            return "Back near your starting rate \(Self.duration(seconds)) after the peak."
        }
        if result.dropIn60s == nil { return "Keep recording: bounce-back needs a minute after your peak." }
        return "Coming down. Keep recording to see when you're back to your starting rate."
    }

    static func clock(_ seconds: Int) -> String { String(format: "%d:%02d", seconds / 60, seconds % 60) }

    static func duration(_ seconds: Int) -> String {
        seconds < 90 ? "\(seconds) seconds" : "\(seconds / 60) min \(seconds % 60) s"
    }
}

/// A simple line of heart rate over the recording.
struct HeartRateChart: View {
    let points: [HRPoint]

    var body: some View {
        Canvas { context, size in
            guard points.count > 1, let last = points.last else {
                let y = size.height / 2
                var line = Path()
                line.move(to: CGPoint(x: 0, y: y))
                line.addLine(to: CGPoint(x: size.width, y: y))
                context.stroke(line, with: .color(Palette.nightStroke), style: StrokeStyle(lineWidth: 1, dash: [4, 4]))
                return
            }
            let values = points.map(\.bpm)
            let low = (values.min() ?? 60) - 5
            let high = (values.max() ?? 100) + 5
            let span = max(last.seconds, 1)
            func position(_ point: HRPoint) -> CGPoint {
                CGPoint(x: point.seconds / span * size.width,
                        y: size.height - (point.bpm - low) / max(high - low, 1) * size.height)
            }
            var line = Path()
            line.move(to: position(points[0]))
            for point in points.dropFirst() { line.addLine(to: position(point)) }
            context.stroke(line, with: .color(Palette.coral),
                           style: StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
        }
        .accessibilityLabel(points.isEmpty ? "Heart rate chart, no readings yet" : "Heart rate chart")
    }
}

/// Pairing, as the SDK reports it: scanning → pick your band → press its button → paired.
struct PairBandSheet: View {
    @Environment(BandLink.self) private var band
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            DisplayTitle("Pair wristband", size: 34)
            content
            Spacer()
            PillButton(title: done ? "Done" : "Cancel", style: done ? .dark : .outline, fullWidth: true) {
                band.endPairing()
                dismiss()
            }
        }
        .foregroundStyle(Palette.ink)
        .padding(Metrics.side)
        .padding(.top, 12)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.white)
        .presentationDetents([.medium, .large])
        .preferredColorScheme(.light)
        .interactiveDismissDisabled(band.pairStep.isOpen && !done)
    }

    private var done: Bool {
        if case .paired = band.pairStep { return true }
        return false
    }

    @ViewBuilder private var content: some View {
        switch band.pairStep {
        case .idle:
            row("antenna.radiowaves.left.and.right", "Starting…")
        case .scanning(let found):
            row("antenna.radiowaves.left.and.right", found.isEmpty ? "Looking for wristbands nearby…" : "Tap your wristband:")
            ForEach(found) { device in
                Button { band.select(device) } label: {
                    ChevronRow(title: device.name, icon: "applewatch", titleSize: 18)
                }
                .buttonStyle(.plain)
            }
        case .connecting(let name):
            row("link", "Connecting to \(name)…")
        case .pressButton(let name):
            row("hand.tap", "Press the button on \(name) while it blinks.")
        case .paired(let name):
            row("checkmark.circle.fill", "\(name) is paired.", tint: Palette.red)
        case .failed(let reason):
            row("exclamationmark.triangle", reason)
            PillButton(title: "Try again", fullWidth: true) { band.beginPairing() }
        }
    }

    private func row(_ symbol: String, _ text: String, tint: Color = Palette.ink) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: symbol).font(.system(size: 22)).foregroundStyle(tint).frame(width: 28)
            Text(text).font(.system(size: 18))
        }
    }
}
