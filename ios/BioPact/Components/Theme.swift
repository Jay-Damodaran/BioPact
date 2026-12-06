import SwiftUI

// BioPact's look: white pages with big, tightly set headlines, a coral-red rewards
// header with contour lines, rounded white cards, black pill buttons, one dark
// screen for the live pact, and a floating capsule tab bar.

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255,
                  opacity: opacity)
    }
}

enum Palette {
    // Coral-red brand colours (rewards header, progress, accents)
    static let coralTop = Color(hex: 0xF27766)
    static let coral = Color(hex: 0xF4504A)
    static let red = Color(hex: 0xD8202E)
    static let blush = Color(hex: 0xFBE3E4)

    // Text and lines
    static let ink = Color(hex: 0x111111)
    static let secondary = Color(hex: 0x6E6E73)
    static let tertiary = Color(hex: 0xA6A6AB)
    static let hairline = Color(hex: 0xE3E3E6)

    // Surfaces
    static let canvas = Color(hex: 0xF4F4F5)
    static let card = Color.white
    static let night = Color(hex: 0x0D0D0D)
    static let nightCard = Color(hex: 0x1E1E1E)
    static let nightStroke = Color(hex: 0x3A3A3A)
}

enum Layout {
    /// Two-column goal grid; rows align to the top so a two-line name never shifts its neighbour.
    static let goalGrid = [GridItem(.flexible(), spacing: 8, alignment: .top),
                           GridItem(.flexible(), spacing: 8, alignment: .top)]
}

enum Metrics {
    static let side: CGFloat = 20          // page margin
    static let tabBarClearance: CGFloat = 120  // space so content scrolls above the tab bar
}

extension View {
    /// A rounded card: white by default, soft shadow, optional outline.
    func card(radius: CGFloat = 22, fill: Color = Palette.card, stroke: Color? = nil,
              shadow: Bool = true) -> some View {
        self
            .background(RoundedRectangle(cornerRadius: radius, style: .continuous).fill(fill))
            .overlay {
                if let stroke {
                    RoundedRectangle(cornerRadius: radius, style: .continuous).stroke(stroke, lineWidth: 1)
                }
            }
            .shadow(color: shadow ? .black.opacity(0.06) : .clear, radius: 18, y: 8)
    }

    /// Hides the navigation bar (iOS only; other platforms ignore it).
    @ViewBuilder func hiddenNavigationBar() -> some View {
        #if os(iOS)
        self.toolbar(.hidden, for: .navigationBar)
        #else
        self
        #endif
    }

    /// Small inline navigation title on pushed screens.
    @ViewBuilder func inlineTitle(_ title: String) -> some View {
        #if os(iOS)
        self.navigationTitle(title).navigationBarTitleDisplayMode(.inline)
        #else
        self.navigationTitle(title)
        #endif
    }

    /// Sentence-case keyboard for goal text (iOS only).
    @ViewBuilder func sentenceKeyboard() -> some View {
        #if os(iOS)
        self.textInputAutocapitalization(.sentences)
        #else
        self
        #endif
    }

    /// URL keyboard without auto-capitalisation (iOS only).
    @ViewBuilder func urlKeyboard() -> some View {
        #if os(iOS)
        self.keyboardType(.URL).textInputAutocapitalization(.never).autocorrectionDisabled()
        #else
        self
        #endif
    }

    /// Invite codes: capitals, no autocorrect (iOS only).
    @ViewBuilder func codeKeyboard() -> some View {
        #if os(iOS)
        self.textInputAutocapitalization(.characters).autocorrectionDisabled().keyboardType(.asciiCapable)
        #else
        self
        #endif
    }

    /// Email keyboard without auto-capitalisation (iOS only).
    @ViewBuilder func emailKeyboard() -> some View {
        #if os(iOS)
        self.keyboardType(.emailAddress).textContentType(.username)
            .textInputAutocapitalization(.never).autocorrectionDisabled()
        #else
        self
        #endif
    }
}
