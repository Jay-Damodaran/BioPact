import SwiftUI
#if canImport(SensorBioSDK)
import SensorBioSDK
#endif

@main
struct BioPactApp: App {
    @State private var model = AppModel()
    @State private var band = BandLink()

    init() {
        #if canImport(SensorBioSDK)
        // Before anything touches the SDK: the hackathon org lives on SensorBio's production API.
        SB_SDK.environment = .production
        #endif
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .environment(band)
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
        // Screens ask for a tab switch (e.g. "show the pact you just started") through the model.
        .onChange(of: model.requestedTab) { _, requested in
            guard let requested else { return }
            tab = requested
            model.requestedTab = nil
        }
        .task { await model.refresh() }
    }
}

#Preview {
    RootView().environment(AppModel()).environment(BandLink())
}
