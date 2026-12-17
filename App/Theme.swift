import SwiftUI

/// GLITCH RGB: a neutral near-black stage, pure RGB accents (red leads, no teal), always dark.
enum Theme {
    static let stage = Color(hex: 0x08080A)
    static let stageLift = Color(hex: 0x1A1A1D)
    static let panel = Color(hex: 0x111113)
    static let raised = Color(hex: 0x1A1A1D)
    static let line = Color(hex: 0x26262A)
    static let ink = Color(hex: 0xEDEDF0)
    static let mute = Color(hex: 0x8B8B93)
    static let red = Color(hex: 0xF0455A)
    static let green = Color(hex: 0x2BFF88)
    static let blue = Color(hex: 0x3D7BFF)
    static let corner: CGFloat = 12
    /// Over the menu-bar window's own blurred backdrop (as in LightPod), discs and cards stay dark but let it show.
    static let glassRaised = raised.opacity(0.77)
    static let glassPanel = panel.opacity(0.87)
    /// Under everything: keeps the glass dark grey even over a white window behind it.
    static let glassTint = Color.black.opacity(0.35)

    /// The RGB split: red shifted left, blue right, behind the original.
    enum Glitch {
        static let offset: CGFloat = 1
        static let opacity = 0.55
        /// Scanline flicker while active: a burst of opacity steps every `interval` seconds.
        static let interval: Duration = .seconds(5)
        static let step: Duration = .milliseconds(45)
        static let burst: [Double] = [0.18, 0.04, 0.14, 0]
        static let lineSpacing: CGFloat = 2
    }
}

/// The applet button look shared with LightPod and LightWrite: monospaced caps with the RGB split, in a thin outline pill.
struct PillLabel: View {
    let title: String
    var lit = false
    var dot = false
    var size: CGFloat = 10

    var body: some View {
        HStack(spacing: 4) {
            if dot { Circle().fill(Theme.ink).frame(width: 5, height: 5) }
            Text(title.uppercased())
                .font(.system(size: size, weight: .medium, design: .monospaced)).tracking(0.6)
                .multilineTextAlignment(.center)
                .foregroundStyle(Theme.ink)
                .glitchSplit()
        }
        .padding(.horizontal, 10).padding(.vertical, 4)
        .background(lit ? Theme.glassRaised : .clear, in: Capsule())
        .overlay(Capsule().strokeBorder(lit ? Theme.ink.opacity(0.45) : Theme.line, lineWidth: 0.75))
        .contentShape(Capsule())
    }
}

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB, red: Double(hex >> 16 & 0xFF) / 255, green: Double(hex >> 8 & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
    }

    /// "#rrggbb", as lightswitch-ctl reports colours.
    init(hexString: String) { self.init(hex: UInt32(hexString.dropFirst(), radix: 16) ?? 0) }
}

extension View {
    /// A red and a blue copy of this view's shape, 1 pt either side, behind it. Static, so Reduce Motion needs nothing.
    /// It draws the view twice more, so keep it to stateless views (text, strokes).
    func glitchSplit() -> some View {
        background {
            ZStack {
                Theme.red.mask { self }.offset(x: -Theme.Glitch.offset)
                Theme.blue.mask { self }.offset(x: Theme.Glitch.offset)
            }
            .opacity(Theme.Glitch.opacity)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
        }
    }

    /// Brief scanline bursts inside `shape` while `active`; none when idle or with Reduce Motion on.
    func scanlineFlicker<S: Shape>(active: Bool, in shape: S) -> some View {
        modifier(ScanlineFlicker(active: active, shape: shape))
    }
}

private struct ScanlineFlicker<S: Shape>: ViewModifier {
    let active: Bool
    let shape: S
    @State private var strength = 0.0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .overlay {
                Canvas { context, size in
                    var y: CGFloat = 0
                    while y < size.height {
                        context.fill(Path(CGRect(x: 0, y: y, width: size.width, height: 1)), with: .color(.white))
                        y += Theme.Glitch.lineSpacing
                    }
                }
                .opacity(strength)
                .clipShape(shape)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
            }
            .task(id: active && !reduceMotion) {
                strength = 0
                guard active, !reduceMotion else { return }
                while !Task.isCancelled {
                    try? await Task.sleep(for: Theme.Glitch.interval)
                    for value in Theme.Glitch.burst where !Task.isCancelled {
                        strength = value
                        try? await Task.sleep(for: Theme.Glitch.step)
                    }
                }
                strength = 0
            }
    }
}
