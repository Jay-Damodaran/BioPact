import CoreImage.CIFilterBuiltins
import SwiftUI

/// The small coloured label above a big headline ("BioPact", "Rewards").
struct BrandMark: View {
    var label: String = "BioPact"
    var color: Color = Palette.red
    var symbol: String = "waveform.circle.fill"

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: symbol)
            Text(label)
        }
        .font(.system(size: 18, weight: .semibold))
        .foregroundStyle(color)
    }
}

/// Big, tightly set headline ("Hey there", "Trending goals").
struct DisplayTitle: View {
    let text: String
    var size: CGFloat = 44
    var color: Color = Palette.ink

    init(_ text: String, size: CGFloat = 44, color: Color = Palette.ink) {
        self.text = text
        self.size = size
        self.color = color
    }

    var body: some View {
        Text(text)
            .font(.system(size: size, weight: .regular))
            .tracking(-size * 0.035)
            .foregroundStyle(color)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// Section header with an optional "See All >" link.
struct SectionHeader: View {
    let title: String
    var actionTitle: String? = nil
    var dark = false
    var action: () -> Void = {}

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title).font(.system(size: 24, weight: .semibold))
            Spacer()
            if let actionTitle {
                Button(action: action) {
                    HStack(spacing: 4) {
                        Text(actionTitle)
                        Image(systemName: "chevron.right").font(.system(size: 14, weight: .semibold))
                    }
                    .font(.system(size: 17, weight: .medium))
                }
                .buttonStyle(.plain)
            }
        }
        .foregroundStyle(dark ? Color.white : Palette.ink)
    }
}

/// Pill-shaped button: solid black, white, or see-through over a photo-like header.
struct PillButton: View {
    enum Style { case dark, light, glass, outline }

    let title: String
    var style: Style = .dark
    var fullWidth = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: 17, weight: .medium))
                .lineLimit(1)
                .minimumScaleFactor(0.85)
                .padding(.horizontal, 26)
                .padding(.vertical, 17)
                .frame(maxWidth: fullWidth ? .infinity : nil)
                .foregroundStyle(foreground)
                .background { background }
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private var foreground: Color {
        switch style {
        case .dark, .glass: return .white
        case .light, .outline: return Palette.ink
        }
    }

    @ViewBuilder private var background: some View {
        switch style {
        case .dark:
            Capsule().fill(Palette.ink)
        case .light:
            Capsule().fill(Color.white)
        case .glass:
            Capsule().fill(Color.black.opacity(0.35))
                .overlay(Capsule().stroke(Color.white.opacity(0.25), lineWidth: 1))
        case .outline:
            Capsule().stroke(Palette.ink, lineWidth: 1.2)
        }
    }
}

/// A full-width list row with a title, subtitle and chevron, separated by a hairline.
struct ChevronRow: View {
    let title: String
    var subtitle: String? = nil
    var icon: String? = nil
    var titleSize: CGFloat = 20
    var showsDivider = true

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 16) {
                if let icon {
                    Image(systemName: icon)
                        .font(.system(size: 26, weight: .light))
                        .frame(width: 38)
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.system(size: titleSize))
                    if let subtitle {
                        Text(subtitle)
                            .font(.system(size: 17))
                            .foregroundStyle(Palette.secondary)
                    }
                }
                Spacer(minLength: 8)
                Image(systemName: "chevron.right").font(.system(size: 18, weight: .regular))
            }
            .foregroundStyle(Palette.ink)
            .padding(.vertical, 22)
            if showsDivider {
                Rectangle().fill(Palette.hairline).frame(height: 1)
            }
        }
        .contentShape(Rectangle())
    }
}

/// Search-style field. Tapping it opens the goal composer; the round button beside it is a shortcut.
struct SearchBar: View {
    let placeholder: String
    var trailingIcon: String? = "plus"
    var dark = false
    var onTap: () -> Void = {}
    var onTrailing: () -> Void = {}

    var body: some View {
        HStack(spacing: 12) {
            Button(action: onTap) {
                HStack(spacing: 12) {
                    Image(systemName: "magnifyingglass").font(.system(size: 20))
                    Text(placeholder).font(.system(size: 18))
                    Spacer()
                }
                .padding(.horizontal, 18)
                .frame(height: 52)
                .foregroundStyle(dark ? Color.white.opacity(0.88) : Palette.ink)
                .background(Capsule().fill(dark ? Palette.nightCard : Color.white))
                .overlay(Capsule().stroke(dark ? Palette.nightStroke : Palette.hairline, lineWidth: 1))
            }
            .buttonStyle(.plain)

            if let trailingIcon {
                Button(action: onTrailing) {
                    Image(systemName: trailingIcon)
                        .font(.system(size: 20))
                        .frame(width: 52, height: 52)
                        .foregroundStyle(dark ? Color.white : Palette.ink)
                        .background(Circle().fill(dark ? Palette.nightCard : Color.white))
                        .overlay(Circle().stroke(dark ? Palette.nightStroke : Palette.hairline, lineWidth: 1))
                }
                .buttonStyle(.plain)
            }
        }
    }
}

/// Three-part progress bar with labels underneath (e.g. JOINED · TOP 3 · FIRST).
struct SegmentedProgress: View {
    let labels: [String]
    let filled: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 8) {
                ForEach(labels.indices, id: \.self) { i in
                    Capsule().fill(i < filled ? Palette.red : Palette.blush).frame(height: 9)
                }
            }
            HStack(spacing: 8) {
                ForEach(labels.indices, id: \.self) { i in
                    Text(labels[i])
                        .font(.system(size: 14, weight: .semibold))
                        .tracking(1.4)
                        .foregroundStyle(i < filled ? Palette.ink : Palette.tertiary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }
}

/// Outlined label with a check mark ("✓ SURPRISE").
struct TagChip: View {
    let text: String
    var symbol = "checkmark.circle"

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: symbol)
            Text(text.uppercased()).tracking(1.2)
        }
        .font(.system(size: 14, weight: .semibold))
        .foregroundStyle(Palette.ink)
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Palette.hairline, lineWidth: 1.2))
    }
}

/// Thin progress bar for leaderboards (progress only, never raw health values).
struct ProgressLine: View {
    let value: Double
    var tint: Color = Palette.red
    var track: Color = Palette.blush

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(track)
                Capsule().fill(tint).frame(width: max(6, geo.size.width * min(max(value, 0), 1)))
            }
        }
        .frame(height: 7)
    }
}

/// Round initials avatar.
struct Avatar: View {
    let name: String
    var highlight = false

    var body: some View {
        Text(String(name.prefix(1)).uppercased())
            .font(.system(size: 17, weight: .semibold))
            .frame(width: 40, height: 40)
            .foregroundStyle(highlight ? Color.white : Palette.ink)
            .background(Circle().fill(highlight ? Palette.red : Palette.canvas))
    }
}

/// Flowing contour lines, drawn over the coral header and the goal artwork.
struct ContourLines: View {
    var color: Color = Color.white.opacity(0.18)
    var count = 34

    var body: some View {
        Canvas { context, size in
            for i in 0..<count {
                var path = Path()
                let base = CGFloat(i) / CGFloat(count) * size.height * 1.5 - size.height * 0.25
                let steps = 64
                for s in 0...steps {
                    let t = CGFloat(s) / CGFloat(steps)
                    let x = t * size.width
                    let wave = sin(t * .pi * 1.7 + CGFloat(i) * 0.19) * 26
                        + cos(t * .pi * 3.1 + CGFloat(i) * 0.07) * 9
                    let y = base + wave - t * size.height * 0.32
                    if s == 0 { path.move(to: CGPoint(x: x, y: y)) } else { path.addLine(to: CGPoint(x: x, y: y)) }
                }
                context.stroke(path, with: .color(color), lineWidth: 0.7)
            }
        }
        .allowsHitTesting(false)
    }
}

/// Goal artwork: a coloured gradient tile with contour lines and an SF Symbol.
struct GoalArt: View {
    let category: GoalCategory
    var symbol: String? = nil
    var symbolSize: CGFloat = 54

    var body: some View {
        ZStack {
            LinearGradient(colors: category.gradient, startPoint: .topLeading, endPoint: .bottomTrailing)
            ContourLines(color: Color.white.opacity(0.13), count: 26)
            Image(systemName: symbol ?? category.symbol)
                .font(.system(size: symbolSize, weight: .light))
                .foregroundStyle(Color.white.opacity(0.92))
        }
        .clipped()
        .accessibilityHidden(true)
    }
}

/// QR code for the Pact Pass (an invite link), drawn with Core Image.
struct QRCodeView: View {
    let text: String

    var body: some View {
        if let image = Self.makeImage(text) {
            Image(decorative: image, scale: 1)
                .interpolation(.none)
                .resizable()
                .scaledToFit()
                .accessibilityLabel("QR code")
        } else {
            Image(systemName: "qrcode").resizable().scaledToFit()
        }
    }

    private static let context = CIContext()

    static func makeImage(_ text: String) -> CGImage? {
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(text.utf8)
        filter.correctionLevel = "M"
        guard let output = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 10, y: 10)) else {
            return nil
        }
        return context.createCGImage(output, from: output.extent)
    }
}

/// Small banner shown when the app is using demo data or hit a problem.
struct NoticeBanner: View {
    let text: String

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "info.circle")
            Text(text).font(.system(size: 15))
            Spacer()
        }
        .foregroundStyle(Palette.ink)
        .padding(14)
        .card(radius: 14, fill: Palette.blush, shadow: false)
    }
}
