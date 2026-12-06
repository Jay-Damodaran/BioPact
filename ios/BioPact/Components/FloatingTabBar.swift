import SwiftUI

enum AppTab: String, CaseIterable, Identifiable {
    case today, goals, rewards, pact, account

    var id: Self { self }

    var title: String {
        switch self {
        case .today: return "Today"
        case .goals: return "Goals"
        case .rewards: return "Rewards"
        case .pact: return "Pact"
        case .account: return "Account"
        }
    }

    var icon: String {
        switch self {
        case .today: return "waveform.circle.fill"
        case .goals: return "text.magnifyingglass"
        case .rewards: return "trophy"
        case .pact: return "person.3"
        case .account: return "person.crop.circle"
        }
    }
}

/// The floating, frosted capsule tab bar.
struct FloatingTabBar: View {
    @Binding var selection: AppTab

    var body: some View {
        HStack(spacing: 0) {
            ForEach(AppTab.allCases) { tab in
                let selected = tab == selection
                Button {
                    selection = tab
                } label: {
                    VStack(spacing: 5) {
                        Image(systemName: tab.icon)
                            .font(.system(size: 22, weight: selected ? .semibold : .regular))
                            .frame(height: 26)
                        Text(tab.title)
                            .font(.system(size: 12, weight: selected ? .semibold : .regular))
                    }
                    .foregroundStyle(selected ? Palette.ink : Palette.secondary)
                    .frame(maxWidth: .infinity)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(tab.title)
                .accessibilityAddTraits(selected ? .isSelected : [])
            }
        }
        .padding(.vertical, 10)
        .padding(.horizontal, 6)
        .background(.ultraThinMaterial, in: Capsule())
        .overlay(Capsule().stroke(Palette.hairline.opacity(0.9), lineWidth: 0.6))
        .shadow(color: .black.opacity(0.10), radius: 18, y: 6)
        .padding(.horizontal, 26)
    }
}
