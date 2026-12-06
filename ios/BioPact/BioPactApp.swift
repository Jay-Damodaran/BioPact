import SwiftUI

@main
struct BioPactApp: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .tint(Palette.red)
        }
    }
}

/// The five tabs with the floating tab bar on top.
struct RootView: View {
    @Environment(AppModel.self) private var model
    @State private var tab: AppTab = .today
    @State private var composing = false

    var body: some View {
        ZStack(alignment: .bottom) {
            Group {
                switch tab {
                case .today: TodayView(tab: $tab, composing: $composing)
                case .goals: GoalsView(composing: $composing)
                case .rewards: RewardsView()
                case .pact: PactView(composing: $composing)
                case .account: AccountView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            FloatingTabBar(selection: $tab)
                .environment(\.colorScheme, .light)
                .padding(.bottom, 4)
        }
        // The Pact tab has a dark header: a dark scheme there gives a white status bar.
        // Every screen sets its own colours, so nothing else changes.
        .preferredColorScheme(tab == .pact ? .dark : .light)
        .sheet(isPresented: $composing) { ComposeGoalSheet() }
        .task { await model.refresh() }
        .beforeYouStart()  // terms + code of conduct, until the person agrees
    }
}

#Preview {
    RootView().environment(AppModel())
}
