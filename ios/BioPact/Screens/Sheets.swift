import SwiftUI

/// Type a goal in plain words; the goal compiler turns it into something the wristband can track.
struct ComposeGoalSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    @State private var working = false
    @State private var result: CompiledGoal?
    @State private var saved = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                BrandMark(label: "New goal")
                DisplayTitle("What's your goal?", size: 40)
                TextField("For example: go to bed at the same time every night", text: $text, axis: .vertical)
                    .textFieldStyle(.plain)
                    .sentenceKeyboard()
                    .font(.system(size: 20))
                    .lineLimit(2...5)
                    .padding(18)
                    .card(radius: 18, stroke: Palette.hairline, shadow: false)

                ScrollView(.horizontal) {
                    HStack(spacing: 10) {
                        ForEach(SampleData.examples, id: \.self) { example in
                            Button(example) { text = example; result = nil }
                                .font(.system(size: 15, weight: .medium))
                                .padding(.horizontal, 14).padding(.vertical, 9)
                                .foregroundStyle(Palette.ink)
                                .background(Capsule().stroke(Palette.hairline))
                                .buttonStyle(.plain)
                        }
                    }
                }
                .scrollIndicators(.hidden)

                PillButton(title: working ? "Working on it…" : "Make it a goal", fullWidth: true) {
                    Task {
                        working = true
                        saved = false
                        result = await model.compile(text)
                        working = false
                    }
                }
                .disabled(working || text.trimmingCharacters(in: .whitespaces).isEmpty)
                .opacity(text.trimmingCharacters(in: .whitespaces).isEmpty ? 0.5 : 1)

                if let result { resultCard(result) }
            }
            .padding(Metrics.side)
            .padding(.top, 10)
        }
        .background(Color.white)
        .presentationDetents([.large])
        .preferredColorScheme(.light)
    }

    private func resultCard(_ goal: CompiledGoal) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            if goal.trackable {
                TagChip(text: goal.category.label, symbol: goal.category.symbol)
                Text(goal.title).font(.system(size: 26, weight: .semibold))
                Text(goal.summary).font(.system(size: 18)).foregroundStyle(Palette.secondary)
                if !goal.message.isEmpty {
                    Text(goal.message).font(.system(size: 16)).foregroundStyle(Palette.secondary)
                }
                if saved {
                    Label("Saved. Find it in Goals to start a pact.", systemImage: "checkmark.circle.fill")
                        .font(.system(size: 17, weight: .medium)).foregroundStyle(Palette.red)
                    PillButton(title: "Done", style: .outline) { dismiss() }
                } else {
                    HStack(spacing: 12) {
                        PillButton(title: "Looks right") {
                            Task { await model.approve(goal); saved = true }
                        }
                        PillButton(title: "Not quite", style: .outline) { result = nil }
                    }
                }
            } else {
                Text(goal.title).font(.system(size: 24, weight: .semibold))
                Text(goal.message).font(.system(size: 18)).foregroundStyle(Palette.secondary)
            }
            if goal.isDemo {
                Text("Demo answer. Log in on the Account tab to use the real goal assistant.")
                    .font(.system(size: 14)).foregroundStyle(Palette.secondary)
            }
        }
        .foregroundStyle(Palette.ink)
        .padding(22)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card(stroke: Palette.hairline)
    }
}

/// Start a pact from a goal: friends (invite codes), solo, or matched with strangers at
/// your level; how first place is decided; and the reward.
struct StartPactSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let goal: Goal
    @State private var mode = "Friends"
    @State private var ranking: RankingMode = .improvement
    @State private var surprise = true
    @State private var working = false
    @State private var error: String?

    private var matching: Bool { mode == "Match me" }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                BrandMark(label: "New pact")
                DisplayTitle(goal.title, size: 36)

                VStack(alignment: .leading, spacing: 12) {
                    Text("Who's in?").font(.system(size: 20, weight: .semibold))
                    HStack(spacing: 10) {
                        ForEach(["Friends", "Solo", "Match me"], id: \.self) { option in
                            Button { mode = option } label: {
                                Text(option)
                                    .font(.system(size: 17, weight: .medium))
                                    .frame(maxWidth: .infinity).padding(.vertical, 14)
                                    .foregroundStyle(mode == option ? Color.white : Palette.ink)
                                    .background(Capsule().fill(mode == option ? Palette.ink : Color.white))
                                    .overlay(Capsule().stroke(mode == option ? Palette.ink : Palette.hairline))
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }

                Text(modeHint).font(.system(size: 15)).foregroundStyle(Palette.secondary).padding(.top, -12)

                if !matching {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("How is first place decided?").font(.system(size: 20, weight: .semibold))
                        ForEach(RankingMode.allCases) { option in
                            Button { ranking = option } label: {
                                HStack(alignment: .top, spacing: 14) {
                                    Image(systemName: ranking == option ? "largecircle.fill.circle" : "circle")
                                        .font(.system(size: 22))
                                        .foregroundStyle(ranking == option ? Palette.red : Palette.tertiary)
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(option.label).font(.system(size: 18, weight: .semibold))
                                        Text(option.detail).font(.system(size: 15)).foregroundStyle(Palette.secondary)
                                            .multilineTextAlignment(.leading)
                                    }
                                    Spacer(minLength: 0)
                                }
                                .foregroundStyle(Palette.ink)
                                .padding(16)
                                .card(radius: 16, stroke: ranking == option ? Palette.ink : Palette.hairline, shadow: false)
                            }
                            .buttonStyle(.plain)
                        }
                    }

                    Toggle(isOn: $surprise) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("Surprise reward").font(.system(size: 19, weight: .semibold))
                            Text("The winner opens a sponsor reward picked to fit the goal.")
                                .font(.system(size: 15)).foregroundStyle(Palette.secondary)
                        }
                    }
                    .tint(Palette.red)
                }

                if let error { NoticeBanner(text: error) }

                PillButton(title: working ? "Working…" : (matching ? "Find a match" : "Start pact"), fullWidth: true) {
                    Task {
                        working = true
                        error = nil
                        model.notice = nil
                        let ok: Bool
                        if matching {
                            ok = await model.joinMatchQueue(goal: goal)
                        } else {
                            ok = await model.startPact(goal: goal, mode: mode, ranking: ranking, surprise: surprise)
                        }
                        working = false
                        if ok { dismiss() } else { error = model.notice ?? "That didn't work. Try again." }
                    }
                }
                .disabled(working)
            }
            .foregroundStyle(Palette.ink)
            .padding(Metrics.side)
            .padding(.top, 10)
        }
        .background(Color.white)
        .presentationDetents([.large])
        .preferredColorScheme(.light)
    }
}

extension StartPactSheet {
    var modeHint: String {
        switch mode {
        case "Friends": return "Starts tomorrow. Invite friends with a code from the Pact tab before then."
        case "Solo": return "Just you against your own normal."
        default: return "We group you with 4–6 people at a similar level who picked the same goal."
        }
    }
}
