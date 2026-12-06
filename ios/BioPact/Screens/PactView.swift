import SwiftUI

/// The live pact: a dark header (pact name, Pact Pass to invite friends, quick actions),
/// then the leaderboard. Leaderboards show progress and place, never raw health values.
struct PactView: View {
    @Environment(AppModel.self) private var model
    @Binding var composing: Bool
    @State private var cheering = false
    @State private var bouncing = false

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
            .navigationDestination(isPresented: $bouncing) { BounceBackView() }
            .hiddenNavigationBar()
        }
    }

    private func darkHeader(_ pact: Pact) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Menu {
                ForEach(model.pacts) { other in
                    Button(other.title) { model.selectedPactID = other.id }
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

            HStack(alignment: .center, spacing: 18) {
                VStack(alignment: .leading, spacing: 10) {
                    Text("Pact Pass").font(.system(size: 26, weight: .semibold))
                    Text("Show this code so friends can join your pact.")
                        .font(.system(size: 17))
                        .foregroundStyle(Color.white.opacity(0.85))
                }
                Spacer()
                QRCodeView(text: pact.inviteLink)
                    .frame(width: 104, height: 104)
                    .padding(8)
                    .background(RoundedRectangle(cornerRadius: 10).fill(Color.white))
            }
            .foregroundStyle(.white)
            .padding(24)
            .card(radius: 22, fill: Palette.nightCard, stroke: Palette.nightStroke, shadow: false)

            ScrollView(.horizontal) {
                HStack(spacing: 14) {
                    quickCard("waveform.path.ecg", "Bounce-back", "Live heart rate from your wristband.") { bouncing = true }
                    quickCard("hands.clap", "Cheers", "Send a boost to someone in your pact.") { cheering = true }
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
            PillButton(title: "Start a pact", style: .light) { composing = true }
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
