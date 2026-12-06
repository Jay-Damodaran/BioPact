import SwiftUI

/// Browse goals: search to describe a new goal, filter by category, open a goal.
struct GoalsView: View {
    @Environment(AppModel.self) private var model
    @Binding var composing: Bool
    @State private var filter: GoalCategory?

    private var shown: [Goal] {
        guard let filter else { return model.goals.mixedCategories }
        return model.goals.filter { $0.category == filter }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 26) {
                    SearchBar(placeholder: "Describe a goal", trailingIcon: "plus",
                              onTap: { composing = true }, onTrailing: { composing = true })
                        .padding(.horizontal, Metrics.side)
                    DisplayTitle("New and trending goals").padding(.horizontal, Metrics.side)
                    chips
                    LazyVGrid(columns: Layout.goalGrid, spacing: 26) {
                        ForEach(shown) { goal in
                            NavigationLink(value: goal) { GoalTile(goal: goal) }.buttonStyle(.plain)
                        }
                    }
                    VStack(alignment: .leading, spacing: 22) {
                        DisplayTitle("Don't see your goal?", size: 40)
                        PillButton(title: "Describe it in your words") { composing = true }
                    }
                    .padding(.horizontal, Metrics.side)
                    .padding(.top, 24)
                }
                .padding(.top, 8)
                .padding(.bottom, Metrics.tabBarClearance)
            }
            .scrollIndicators(.hidden)
            .background(Color.white)
            .navigationDestination(for: Goal.self) { GoalDetailView(goal: $0) }
            .hiddenNavigationBar()
        }
    }

    private var chips: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 10) {
                chip("All", selected: filter == nil) { filter = nil }
                ForEach(GoalCategory.allCases) { category in
                    chip(category.label, selected: filter == category) { filter = category }
                }
            }
            .padding(.horizontal, Metrics.side)
        }
        .scrollIndicators(.hidden)
    }

    private func chip(_ title: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 16, weight: .medium))
                .padding(.horizontal, 18)
                .padding(.vertical, 10)
                .foregroundStyle(selected ? Color.white : Palette.ink)
                .background(Capsule().fill(selected ? Palette.ink : Color.white))
                .overlay(Capsule().stroke(selected ? Palette.ink : Palette.hairline, lineWidth: 1))
        }
        .buttonStyle(.plain)
    }
}

/// One goal: artwork, what counts as a good day, a quick look at past days, start a pact.
struct GoalDetailView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let goal: Goal
    @State private var showPreview = false
    @State private var starting = false

    var body: some View {
        ZStack(alignment: .topLeading) {
            content
            Button { dismiss() } label: {
                Image(systemName: "chevron.left")
                    .font(.system(size: 18, weight: .semibold))
                    .frame(width: 44, height: 44)
                    .foregroundStyle(Palette.ink)
                    .background(Circle().fill(Color.white))
                    .shadow(color: .black.opacity(0.15), radius: 8, y: 2)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Back")
            .padding(.leading, Metrics.side)
            .padding(.top, 6)
        }
        .hiddenNavigationBar()
        .sheet(isPresented: $starting) { StartPactSheet(goal: goal) }
    }

    private var content: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                GoalArt(category: goal.category, symbol: goal.symbol, symbolSize: 90)
                    .frame(height: 380)
                VStack(alignment: .leading, spacing: 18) {
                    BrandMark(label: goal.category.label, symbol: goal.category.symbol)
                    DisplayTitle(goal.title, size: 42)
                    Text(goal.summary).font(.system(size: 20)).foregroundStyle(Palette.secondary)
                    Text("Goal: \(goal.schedule)").font(.system(size: 17, weight: .medium))
                    VStack(spacing: 12) {
                        PillButton(title: "Start a pact", fullWidth: true) { starting = true }
                        PillButton(title: showPreview ? "Hide past days" : "Test on my past data",
                                   style: .outline, fullWidth: true) {
                            withAnimation(.snappy) { showPreview.toggle() }
                        }
                    }
                    .padding(.top, 8)
                    if showPreview { PastDaysPreview(goalID: goal.id) }
                    Button {
                        model.toggleSaved(goal)
                    } label: {
                        Label(model.savedGoalIDs.contains(goal.id) ? "Saved" : "Save goal",
                              systemImage: model.savedGoalIDs.contains(goal.id) ? "heart.fill" : "heart")
                            .font(.system(size: 17, weight: .medium))
                            .foregroundStyle(model.savedGoalIDs.contains(goal.id) ? Palette.red : Palette.ink)
                    }
                    .buttonStyle(.plain)
                    .padding(.top, 6)
                }
                .padding(.horizontal, Metrics.side)
                .padding(.top, 28)
            }
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .scrollIndicators(.hidden)
        .ignoresSafeArea(edges: .top)
        .background(Color.white)
    }
}

/// "Test on my past data": which of the last 14 days would have counted.
/// Demo pattern for now; with the server connected, this is the scoring engine's preview.
struct PastDaysPreview: View {
    let goalID: Int

    private var days: [Bool] {
        (0..<14).map { (($0 * 7 + goalID * 3) % 10) < 7 }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Your last 14 days").font(.system(size: 19, weight: .semibold))
            HStack(spacing: 6) {
                ForEach(days.indices, id: \.self) { i in
                    RoundedRectangle(cornerRadius: 4)
                        .fill(days[i] ? Palette.red : Palette.blush)
                        .frame(height: 34)
                }
            }
            Text("You'd have met this goal on \(days.filter { $0 }.count) of 14 days.")
                .font(.system(size: 17)).foregroundStyle(Palette.secondary)
        }
        .padding(20)
        .card(stroke: Palette.hairline, shadow: false)
    }
}
