import SwiftUI

/// Rewards: how close you are to first place, what winning gets you, your wallet.
struct RewardsView: View {
    @Environment(AppModel.self) private var model

    private var focus: Pact? { model.pacts.first }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    header
                    standingCard
                        .padding(.horizontal, Metrics.side)
                        .offset(y: -150)
                        .padding(.bottom, -150)
                    benefits.padding(.top, 44)
                    rows.padding(.top, 36)
                    partnerPerk.padding(.top, 44)
                    wallet.padding(.top, 44)
                }
                .padding(.bottom, Metrics.tabBarClearance)
            }
            .scrollIndicators(.hidden)
            .ignoresSafeArea(edges: .top)
            .background(Palette.canvas)
            .navigationDestination(for: RewardsRoute.self) { route in
                switch route {
                case .rankingModes: RankingModesView()
                case .wallet: WalletView()
                }
            }
            .hiddenNavigationBar()
        }
    }

    private var header: some View {
        ZStack(alignment: .bottomLeading) {
            LinearGradient(colors: [Palette.coralTop, Palette.coral], startPoint: .topTrailing, endPoint: .bottomLeading)
            ContourLines()
            VStack(alignment: .leading, spacing: 8) {
                BrandMark(label: "Rewards", color: .white)
                Text("First place").font(.system(size: 46, weight: .bold)).tracking(-1).foregroundStyle(.white)
            }
            .padding(.horizontal, Metrics.side)
            .padding(.bottom, 178)
        }
        .frame(height: 470)
    }

    @ViewBuilder private var standingCard: some View {
        VStack(alignment: .leading, spacing: 20) {
            if let pact = focus {
                if pact.goodDaysToFirst == 0 {
                    Text("1st").font(.system(size: 54, weight: .bold)).foregroundStyle(Palette.ink)
                    (Text("You're leading ") + Text(pact.title).bold())
                        .font(.system(size: 21)).foregroundStyle(Palette.ink)
                } else {
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Text("\(pact.goodDaysToFirst)").font(.system(size: 54, weight: .bold))
                        Text(pact.goodDaysToFirst == 1 ? "good day" : "good days").font(.system(size: 20, weight: .semibold))
                    }
                    .foregroundStyle(Palette.ink)
                    (Text("Away from first place in ") + Text(pact.title).bold())
                        .font(.system(size: 21)).foregroundStyle(Palette.ink)
                }
                SegmentedProgress(labels: ["JOINED", "TOP 3", "FIRST"], filled: pact.standingSegments)
                    .padding(.top, 6)
            } else {
                Text("Join a pact").font(.system(size: 40, weight: .bold))
                Text("Win first place to earn a reward.").font(.system(size: 20))
            }
            Rectangle().fill(Palette.hairline).frame(height: 1)
            Text("Rewards shown here are demo offers. Sponsors never see your health data.")
                .font(.system(size: 15)).foregroundStyle(Palette.secondary)
        }
        .padding(26)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card()
    }

    private var benefits: some View {
        VStack(alignment: .leading, spacing: 16) {
            SectionHeader(title: "Top Benefits").padding(.horizontal, Metrics.side)
            ScrollView(.horizontal) {
                HStack(spacing: 14) {
                    ForEach(SampleData.benefits) { benefit in
                        HStack(alignment: .top, spacing: 18) {
                            Image(systemName: benefit.symbol).font(.system(size: 30, weight: .light))
                            VStack(alignment: .leading, spacing: 8) {
                                Text(benefit.title).font(.system(size: 20, weight: .semibold))
                                Text(benefit.subtitle).font(.system(size: 17)).foregroundStyle(Palette.secondary)
                            }
                        }
                        .foregroundStyle(Palette.ink)
                        .padding(24)
                        .frame(width: 300, height: 140, alignment: .topLeading)
                        .card()
                    }
                }
                .padding(.horizontal, Metrics.side)
                .padding(.vertical, 10)
            }
            .scrollIndicators(.hidden)
        }
    }

    private var rows: some View {
        VStack(spacing: 0) {
            Rectangle().fill(Palette.hairline).frame(height: 1)
            NavigationLink(value: RewardsRoute.rankingModes) {
                ChevronRow(title: "How first place is decided", icon: "mountain.2", titleSize: 22)
            }
            .buttonStyle(.plain)
            NavigationLink(value: RewardsRoute.wallet) {
                ChevronRow(title: "Rewards wallet", icon: "qrcode", titleSize: 22, showsDivider: false)
            }
            .buttonStyle(.plain)
            Rectangle().fill(Palette.hairline).frame(height: 1)
        }
        .padding(.horizontal, Metrics.side)
        .background(Color.white)
    }

    private var partnerPerk: some View {
        VStack(alignment: .leading, spacing: 16) {
            SectionHeader(title: "Partner Perks", actionTitle: "See All").padding(.horizontal, Metrics.side)
            ZStack(alignment: .bottomLeading) {
                LinearGradient(colors: [Color(hex: 0x2C2C30), Color.black], startPoint: .top, endPoint: .bottom)
                ContourLines(color: Color.white.opacity(0.07))
                Image(systemName: "waveform.path.ecg")
                    .font(.system(size: 150, weight: .ultraLight))
                    .foregroundStyle(Color.white.opacity(0.16))
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
                    .padding(.top, 34)
                    .padding(.trailing, 20)
                HStack(alignment: .bottom) {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("SensorBio").font(.system(size: 32, weight: .bold))
                        Text("Pact winners get 15% off a band upgrade (demo offer).")
                            .font(.system(size: 19))
                    }
                    Spacer()
                    Image(systemName: "chevron.right").font(.system(size: 22))
                }
                .foregroundStyle(.white)
                .padding(26)
            }
            .frame(height: 300)
            .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
            .padding(.horizontal, Metrics.side)
        }
    }

    private var wallet: some View {
        VStack(alignment: .leading, spacing: 16) {
            SectionHeader(title: "Your Rewards").padding(.horizontal, Metrics.side)
            ForEach(model.coupons) { coupon in
                CouponCard(coupon: coupon).padding(.horizontal, Metrics.side)
            }
        }
    }
}

enum RewardsRoute: Hashable { case rankingModes, wallet }

/// A coupon in the wallet: hidden surprises open with a tap, then show the code.
struct CouponCard: View {
    @Environment(AppModel.self) private var model
    let coupon: Coupon

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            TagChip(text: coupon.surprise ? "Surprise" : "Chosen",
                    symbol: coupon.surprise ? "gift" : "checkmark.circle")
            if coupon.revealed {
                Text(coupon.title).font(.system(size: 24, weight: .semibold))
                Text("\(coupon.sponsor) · \(coupon.discount)").font(.system(size: 17)).foregroundStyle(Palette.secondary)
                if let code = coupon.code {
                    Text(code)
                        .font(.system(size: 20, weight: .semibold, design: .monospaced))
                        .padding(.vertical, 12).padding(.horizontal, 16)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .card(radius: 12, fill: Palette.canvas, shadow: false)
                }
                Button(coupon.redeemed ? "Used" : "Use coupon") { Task { await model.redeem(coupon) } }
                    .font(.system(size: 18, weight: .semibold))
                    .foregroundStyle(coupon.redeemed ? Palette.tertiary : Palette.ink)
                    .disabled(coupon.redeemed)
                    .buttonStyle(.plain)
            } else {
                Text("You won a surprise reward").font(.system(size: 24, weight: .semibold))
                Text("First place pays off. Open it to see what you got.")
                    .font(.system(size: 17)).foregroundStyle(Palette.secondary)
                PillButton(title: "Open reward") { Task { await model.reveal(coupon) } }
            }
        }
        .foregroundStyle(Palette.ink)
        .padding(24)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card()
    }
}

struct RankingModesView: View {
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                DisplayTitle("How first place is decided", size: 38)
                Text("The person who creates a pact picks one. Everyone is scored against their own normal, and rest days on low-recovery days never count against you.")
                    .font(.system(size: 18)).foregroundStyle(Palette.secondary)
                ForEach(RankingMode.allCases) { mode in
                    HStack(alignment: .top, spacing: 18) {
                        Image(systemName: mode.symbol).font(.system(size: 28, weight: .light)).frame(width: 36)
                        VStack(alignment: .leading, spacing: 6) {
                            Text(mode.label).font(.system(size: 21, weight: .semibold))
                            Text(mode.detail).font(.system(size: 17)).foregroundStyle(Palette.secondary)
                        }
                    }
                    .padding(22)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .card(stroke: Palette.hairline, shadow: false)
                }
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Color.white)
        .inlineTitle("Ranking")
    }
}

struct WalletView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                DisplayTitle("Rewards wallet", size: 38)
                if model.coupons.isEmpty {
                    Text("Win first place in a pact to earn your first reward.")
                        .font(.system(size: 18)).foregroundStyle(Palette.secondary)
                }
                ForEach(model.coupons) { CouponCard(coupon: $0) }
            }
            .padding(Metrics.side)
            .padding(.bottom, Metrics.tabBarClearance)
        }
        .background(Palette.canvas)
        .inlineTitle("Wallet")
    }
}
