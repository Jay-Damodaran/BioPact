import SwiftUI

/// The live pact: a dark header (pact name, invite code for friends, quick actions), then
/// matchmaking status and the leaderboard. Leaderboards show progress and place, never raw
/// health values.
struct PactView: View {
    @Environment(AppModel.self) private var model
    @Binding var composing: Bool
    @State private var cheering = false
    @State private var bouncing = false
    @State private var joining = false
    @State private var inviteCodes: [Int: String] = [:]  // pact id -> code made this session
    @State private var gettingCode = false
    @State private var confirmingLeave = false

    private var pact: Pact? {
        model.pacts.first { $0.id == model.selectedPactID } ?? model.pacts.first
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                if let pact {
                    VStack(alignment: .leading, spacing: 0) {
                        darkHeader(pact)
                        lightSection(pact)
                    }
                    .padding(.bottom, Metrics.tabBarClearance)
                } else {
                    empty
                }
            }
            .scrollIndicators(.hidden)
            .background(alignment: .top) {
                VStack(spacing: 0) {
                    Palette.night.frame(height: 400)
                    Color.white
                }
                .ignoresSafeArea()
            }
            .sheet(isPresented: $cheering) {
                if let pact { CheersSheet(pact: pact) }
            }
            .sheet(isPresented: $joining) { JoinPactSheet() }
            .navigationDestination(isPresented: $bouncing) { BounceBackView() }
            .hiddenNavigationBar()
        }
    }

    private func darkHeader(_ pact: Pact) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Menu {
                ForEach(model.pacts) { other in
                    // Several pacts can share a goal's title, so say which one each is.
                    Button("\(other.title) · \(other.mode), \(other.timeLeftText)") { model.selectedPactID = other.id }
                }
            } label: {
                VStack(alignment: .leading, spacing: 6) {
                    HStack(spacing: 8) {
                        Text(pact.title).font(.system(size: 34, weight: .bold))
                        Image(systemName: "chevron.right").font(.system(size: 22, weight: .semibold))
                    }
                    Text("\(pact.mode) pact · \(pact.timeLeftText)")
                        .font(.system(size: 18))
                        .foregroundStyle(Color.white.opacity(0.85))
                }
                .foregroundStyle(.white)
            }
            .buttonStyle(.plain)

            SearchBar(placeholder: "Send a cheer", trailingIcon: nil, dark: true, onTap: { cheering = true })

            inviteCard(pact)

            ScrollView(.horizontal) {
                HStack(spacing: 14) {
                    quickCard("waveform.path.ecg", "Bounce-back", "Live heart rate from your wristband.") { bouncing = true }
                    quickCard("hands.clap", "Cheers", "Send a boost to someone in your pact.") { cheering = true }
                    quickCard("person.badge.plus", "Join with code", "A friend sent you a code? Enter it here.") { joining = true }
                    quickCard("bed.double", "Rest days", "Low recovery? A missed workout is excused.") {}
                    quickCard("plus.circle", "New pact", "Start another goal with friends.") { composing = true }
                }
                .padding(.horizontal, Metrics.side)
            }
            .scrollIndicators(.hidden)
            .padding(.horizontal, -Metrics.side)
        }
        .padding(.horizontal, Metrics.side)
        .padding(.top, 12)
        .padding(.bottom, 30)
        .background(Palette.night)
    }

    /// Logged in: a real invite code for friends pacts that haven't started. Sample data: the
    /// Pact Pass look, so the demo still shows the idea.
    @ViewBuilder private func inviteCard(_ pact: Pact) -> some View {
        if !model.loggedIn {
            passLayout(title: "Pact Pass", text: "Show this code so friends can join your pact.", qr: pact.inviteLink)
        } else if pact.canInvite {
            if let code = inviteCodes[pact.id] {
                passLayout(title: code, text: "Friends tap Join with code and enter this before the pact starts.",
                           qr: code, monospaced: true)
            } else {
                VStack(alignment: .leading, spacing: 14) {
                    Text("Invite friends").font(.system(size: 26, weight: .semibold))
                    Text("Get a code your friends can enter to join before the pact starts.")
                        .font(.system(size: 17)).foregroundStyle(Color.white.opacity(0.85))
                    PillButton(title: gettingCode ? "Getting a code…" : "Get invite code", style: .light, fullWidth: true) {
                        Task {
                            gettingCode = true
                            if let code = await model.inviteCode(for: pact) { inviteCodes[pact.id] = code }
                            gettingCode = false
                        }
                    }
                    .disabled(gettingCode)
                }
                .foregroundStyle(.white)
                .padding(24)
                .frame(maxWidth: .infinity, alignment: .leading)
                .card(radius: 22, fill: Palette.nightCard, stroke: Palette.nightStroke, shadow: false)
            }
        }
    }

    private func passLayout(title: String, text: String, qr: String, monospaced: Bool = false) -> some View {
        HStack(alignment: .center, spacing: 18) {
            VStack(alignment: .leading, spacing: 10) {
                Text(title).font(.system(size: 26, weight: .semibold, design: monospaced ? .monospaced : .default))
                    .accessibilityLabel(monospaced ? "Invite code \(title.map(String.init).joined(separator: " "))" : title)
                Text(text)
                    .font(.system(size: 17))
                    .foregroundStyle(Color.white.opacity(0.85))
            }
            Spacer()
            QRCodeView(text: qr)
                .frame(width: 104, height: 104)
                .padding(8)
                .background(RoundedRectangle(cornerRadius: 10).fill(Color.white))
        }
        .foregroundStyle(.white)
        .padding(24)
        .card(radius: 22, fill: Palette.nightCard, stroke: Palette.nightStroke, shadow: false)
    }

    /// Goals this person is waiting to be matched on, with a demo "match now" button.
    @ViewBuilder private var matchQueueCards: some View {
        ForEach(model.matchQueue) { entry in
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .top, spacing: 14) {
                    Image(systemName: "person.3").font(.system(size: 24, weight: .light))
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Finding your match").font(.system(size: 20, weight: .semibold))
                        Text("\(entry.title) · \(entry.waitingCount) of \(entry.needed) people waiting")
                            .font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    }
                    Spacer(minLength: 0)
                }
                HStack(spacing: 10) {
                    if model.serverDemoMode {
                        PillButton(title: "Match now (demo)") { Task { await model.runDemoMatching() } }
                    }
                    PillButton(title: "Leave", style: .outline) { Task { await model.leaveMatchQueue(entry) } }
                }
            }
            .foregroundStyle(Palette.ink)
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
            .card(radius: 20, stroke: Palette.hairline, shadow: false)
        }
    }

    private func quickCard(_ symbol: String, _ title: String, _ subtitle: String,
                           action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 10) {
                    Image(systemName: symbol)
                    Text(title).font(.system(size: 21, weight: .semibold))
                }
                Rectangle().fill(Palette.nightStroke).frame(height: 1)
                Text(subtitle).font(.system(size: 16)).foregroundStyle(Color.white.opacity(0.85))
                    .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .foregroundStyle(.white)
            .padding(20)
            .frame(width: 230, height: 150, alignment: .topLeading)
            .card(radius: 20, fill: Palette.nightCard, stroke: Palette.nightStroke, shadow: false)
        }
        .buttonStyle(.plain)
    }

    private func lightSection(_ pact: Pact) -> some View {
        VStack(alignment: .leading, spacing: 26) {
            matchQueueCards
            if model.loggedIn, let notice = model.notice { NoticeBanner(text: notice) }

            HStack(spacing: 18) {
                Image(systemName: "bell.badge").font(.system(size: 28, weight: .light))
                VStack(alignment: .leading, spacing: 4) {
                    Text("Turn on notifications").font(.system(size: 21, weight: .semibold))
                    Text("Get cheers and pact results as they happen.")
                        .font(.system(size: 17)).foregroundStyle(Palette.secondary)
                }
                Spacer()
                Image(systemName: "chevron.right").font(.system(size: 20))
            }
            .foregroundStyle(Palette.ink)
            .padding(22)
            .card(stroke: Palette.hairline, shadow: false)

            VStack(alignment: .leading, spacing: 6) {
                SectionHeader(title: "Leaderboard")
                Text("Ranked by \(pact.ranking.label.lowercased()). Prize: \(pact.rewardTitle.lowercased()).")
                    .font(.system(size: 16)).foregroundStyle(Palette.secondary)
            }

            VStack(spacing: 10) {
                ForEach(pact.members) { member in
                    LeaderboardRow(member: member)
                }
            }

            Text(pact.summary)
                .font(.system(size: 17))
                .foregroundStyle(Palette.secondary)

            // Ended pacts keep their result, so there is nothing to leave (same as the web app).
            if !pact.ended {
                Button { confirmingLeave = true } label: {
                    Label("Leave this pact", systemImage: "rectangle.portrait.and.arrow.right")
                        .font(.system(size: 17, weight: .medium))
                        .foregroundStyle(Palette.red)
                }
                .buttonStyle(.plain)
                .confirmationDialog("Leave \(pact.title)?", isPresented: $confirmingLeave, titleVisibility: .visible) {
                    Button("Leave pact", role: .destructive) { Task { await model.leavePact(pact) } }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    Text("It disappears from your pacts and you stop being scored. You can't rejoin it.")
                }
            }
        }
        .padding(.horizontal, Metrics.side)
        .padding(.top, 28)
        .background(Color.white)
    }

    private var empty: some View {
        VStack(alignment: .leading, spacing: 22) {
            DisplayTitle("No pact yet", size: 44, color: .white)
            Text("Pick a goal and invite a friend, or get matched with someone at your level.")
                .font(.system(size: 19)).foregroundStyle(Color.white.opacity(0.85))
            HStack(spacing: 10) {
                PillButton(title: "Start a pact", style: .light) { composing = true }
                PillButton(title: "Join with code", style: .glass) { joining = true }
            }
            matchQueueCards
        }
        .padding(Metrics.side)
        .padding(.top, 60)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct LeaderboardRow: View {
    let member: Member

    var body: some View {
        HStack(spacing: 14) {
            Text(member.place.map { "\($0)" } ?? "–")
                .font(.system(size: 20, weight: .bold))
                .frame(width: 26)
            Avatar(name: member.name, highlight: member.isMe)
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text(member.name).font(.system(size: 18, weight: member.isMe ? .semibold : .regular))
                    Spacer()
                    if member.place == 1 {
                        Image(systemName: "crown.fill").foregroundStyle(Palette.red)
                    }
                }
                ProgressLine(value: member.progress)
            }
        }
        .foregroundStyle(Palette.ink)
        .padding(16)
        .card(radius: 16, fill: member.isMe ? Palette.blush.opacity(0.55) : Color.white,
              stroke: Palette.hairline, shadow: false)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(member.place.map { "Place \($0)" } ?? "Not placed"), \(member.name), \(Int((member.progress * 100).rounded())) percent of the way to the leader")
    }
}

/// Quick cheers. Delivered once and never stored (team rule).
struct CheersSheet: View {
    @Environment(\.dismiss) private var dismiss
    let pact: Pact
    @State private var recipient: Int?
    @State private var sent: String?

    private var others: [Member] { pact.members.filter { !$0.isMe } }

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            DisplayTitle("Send a cheer", size: 36)
            if others.isEmpty {
                Text("No one else is in this pact yet. Invite a friend with your Pact Pass.")
                    .font(.system(size: 18)).foregroundStyle(Palette.secondary)
            }
            ScrollView(.horizontal) {
                HStack(spacing: 10) {
                    ForEach(others) { member in
                        Button { recipient = member.id } label: {
                            HStack(spacing: 8) {
                                Avatar(name: member.name, highlight: recipient == member.id)
                                Text(member.name).font(.system(size: 17, weight: .medium))
                            }
                            .padding(.trailing, 14)
                            .background(Capsule().stroke(recipient == member.id ? Palette.red : Palette.hairline))
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .scrollIndicators(.hidden)
            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 12) {
                ForEach(SampleData.cheers, id: \.self) { cheer in
                    Button {
                        sent = cheer
                    } label: {
                        Text(cheer)
                            .font(.system(size: 17, weight: .medium))
                            .frame(maxWidth: .infinity, minHeight: 56)
                            .card(radius: 14, stroke: Palette.hairline, shadow: false)
                    }
                    .buttonStyle(.plain)
                    .disabled(recipient == nil)
                    .opacity(recipient == nil ? 0.5 : 1)
                }
            }
            if let sent {
                Label("Sent “\(sent)”", systemImage: "checkmark.circle.fill")
                    .font(.system(size: 17, weight: .medium))
                    .foregroundStyle(Palette.red)
            }
            Spacer()
            PillButton(title: "Done", fullWidth: true) { dismiss() }
        }
        .foregroundStyle(Palette.ink)
        .padding(Metrics.side)
        .padding(.top, 12)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.white)
        .onAppear { if recipient == nil { recipient = others.first?.id } }
        .presentationDetents([.medium, .large])
        .preferredColorScheme(.light)
    }
}

/// Join a friend's pact with the code they shared: look it up, see what it is, then join.
struct JoinPactSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var code = ""
    @State private var preview: InvitePreviewDTO?
    @State private var error: String?
    @State private var working = false

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            DisplayTitle("Join with code", size: 34)
            Text("Enter the 6-character code a friend shared from their Pact tab.")
                .font(.system(size: 17)).foregroundStyle(Palette.secondary)
            TextField("ABC123", text: $code)
                .textFieldStyle(.plain)
                .codeKeyboard()
                .font(.system(size: 28, weight: .semibold, design: .monospaced))
                .padding(16)
                .card(radius: 14, stroke: Palette.hairline, shadow: false)
                .onChange(of: code) { _, _ in preview = nil; error = nil }

            if let preview {
                VStack(alignment: .leading, spacing: 8) {
                    Text(preview.title).font(.system(size: 22, weight: .semibold))
                    Text(preview.summary).font(.system(size: 16)).foregroundStyle(Palette.secondary)
                    Text("\(preview.memberCount)\(preview.maxMembers.map { " of \($0)" } ?? "") in: \(preview.memberNames.joined(separator: ", "))")
                        .font(.system(size: 16))
                    Text("Runs \(preview.startDate) to \(preview.endDate)").font(.system(size: 15)).foregroundStyle(Palette.secondary)
                }
                .padding(18)
                .frame(maxWidth: .infinity, alignment: .leading)
                .card(radius: 16, stroke: Palette.hairline, shadow: false)
            }
            if let error { NoticeBanner(text: error) }
            Spacer()
            PillButton(title: working ? "Working…" : (preview == nil ? "Find pact" : "Join pact"), fullWidth: true) {
                Task { await next() }
            }
            .disabled(working || AppModel.cleanCode(code).count < 6)
            .opacity(AppModel.cleanCode(code).count < 6 ? 0.5 : 1)
            PillButton(title: "Cancel", style: .outline, fullWidth: true) { dismiss() }
        }
        .foregroundStyle(Palette.ink)
        .padding(Metrics.side)
        .padding(.top, 12)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.white)
        .presentationDetents([.large])
        .preferredColorScheme(.light)
    }

    private func next() async {
        working = true
        error = nil
        defer { working = false }
        do {
            if preview == nil {
                preview = try await model.previewInvite(code)
            } else {
                try await model.acceptInvite(code)
                dismiss()
            }
        } catch {
            self.error = AppModel.describe(error)
        }
    }
}
