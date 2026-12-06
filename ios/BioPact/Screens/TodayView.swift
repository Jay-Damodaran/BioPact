import SwiftUI

/// Home: a big header with a headline and pill buttons, your pacts, trending goals.
struct TodayView: View {
    @Environment(AppModel.self) private var model
    @Binding var tab: AppTab
    @Binding var composing: Bool

    var body: some View {
        NavigationStack {
            ZStack(alignment: .top) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 0) {
                        hero
                        if let notice = model.notice {
                            NoticeBanner(text: notice).padding(.horizontal, Metrics.side).padding(.top, 20)
                        }
                        yourPacts
                        trending
                        closing
                    }
                    .padding(.bottom, Metrics.tabBarClearance)
                }
                .scrollIndicators(.hidden)
                .ignoresSafeArea(edges: .top)

                SearchBar(placeholder: "Describe a goal", trailingIcon: "bell",
                          onTap: { composing = true })
                    .padding(.horizontal, Metrics.side)
                    .padding(.top, 6)
            }
            .background(Color.white)
            .navigationDestination(for: Goal.self) { GoalDetailView(goal: $0) }
            .hiddenNavigationBar()
        }
    }

    private var hero: some View {
        ZStack(alignment: .bottomLeading) {
            LinearGradient(colors: [Color(hex: 0xC9CBD2), Color(hex: 0x6E717C), Color(hex: 0x1C1D22)],
                           startPoint: .top, endPoint: .bottom)
            ContourLines(color: Color.white.opacity(0.10), count: 40)
            VStack(alignment: .leading, spacing: 18) {
                DisplayTitle("Beat your normal.", size: 48, color: .white)
                Text("Make a pact with friends. Your wristband keeps score, fairly.")
                    .font(.system(size: 20))
                    .foregroundStyle(Color.white.opacity(0.9))
                VStack(alignment: .leading, spacing: 14) {
                    PillButton(title: "Start a pact", style: .glass) { composing = true }
                    PillButton(title: "Browse goals", style: .glass) { tab = .goals }
                }
                .padding(.top, 10)
            }
            .padding(.horizontal, Metrics.side)
            .padding(.bottom, 44)
        }
        .frame(height: 600)
    }

    @ViewBuilder private var yourPacts: some View {
        VStack(alignment: .leading, spacing: 18) {
            DisplayTitle("Your pacts", size: 40)
            if model.pacts.isEmpty {
                Text("No pacts yet. Start one and invite a friend.")
                    .font(.system(size: 18)).foregroundStyle(Palette.secondary)
            } else {
                ScrollView(.horizontal) {
                    HStack(spacing: 14) {
                        ForEach(model.pacts) { pact in
                            Button {
                                model.selectedPactID = pact.id
                                tab = .pact
                            } label: { PactSummaryCard(pact: pact) }
                                .buttonStyle(.plain)
                        }
                    }
                    .padding(.vertical, 12)
                    .padding(.horizontal, Metrics.side)
                }
                .scrollIndicators(.hidden)
                .padding(.horizontal, -Metrics.side)
            }
        }
        .padding(.horizontal, Metrics.side)
        .padding(.top, 44)
    }

    private var trending: some View {
        VStack(alignment: .leading, spacing: 22) {
            DisplayTitle("Trending goals", size: 40).padding(.horizontal, Metrics.side)
            LazyVGrid(columns: Layout.goalGrid, spacing: 22) {
                ForEach(model.goals.mixedCategories.prefix(6)) { goal in
                    NavigationLink(value: goal) { GoalTile(goal: goal) }.buttonStyle(.plain)
                }
            }
        }
        .padding(.top, 44)
    }

    private var closing: some View {
        VStack(alignment: .leading, spacing: 26) {
            DisplayTitle("Ready for a new challenge?", size: 40)
            PillButton(title: "Start a pact") { composing = true }
        }
        .padding(.horizontal, Metrics.side)
        .padding(.top, 56)
    }
}

/// A pact card for the horizontal "Your pacts" row.
struct PactSummaryCard: View {
    let pact: Pact

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                TagChip(text: pact.category.label, symbol: pact.category.symbol)
                Spacer()
                Text(pact.ended ? "Ended" : "\(pact.daysLeft)d left").font(.system(size: 15)).foregroundStyle(Palette.secondary)
            }
            Text(pact.title).font(.system(size: 24, weight: .semibold)).foregroundStyle(Palette.ink)
            if let me = pact.me {
                Text(me.place == 1 ? "You're in first place" : "You're in place \(me.place.map(String.init) ?? "–")")
                    .font(.system(size: 17)).foregroundStyle(Palette.secondary)
                ProgressLine(value: me.progress)
            }
        }
        .padding(20)
        .frame(width: 290, alignment: .leading)
        .card(stroke: Palette.hairline)
    }
}

/// Goal artwork with its name underneath, like a product grid.
struct GoalTile: View {
    let goal: Goal

    var body: some View {
        VStack(spacing: 12) {
            GoalArt(category: goal.category, symbol: goal.symbol)
                .aspectRatio(0.84, contentMode: .fit)
            Text(goal.title)
                .font(.system(size: 19))
                .foregroundStyle(Palette.ink)
                .multilineTextAlignment(.center)
                .lineLimit(2, reservesSpace: true)
                .padding(.horizontal, 6)
        }
        .accessibilityElement(children: .combine)
    }
}
