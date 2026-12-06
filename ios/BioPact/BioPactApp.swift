import SwiftUI

@main
struct BioPactApp: App {
    @State private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .preferredColorScheme(.light)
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
                .padding(.bottom, 4)
        }
        .sheet(isPresented: $composing) { ComposeGoalSheet() }
        .task { await model.refresh() }
    }
}

#Preview {
    RootView().environment(AppModel())
}
