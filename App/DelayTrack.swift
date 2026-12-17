import AppKit
import SwiftUI

/// The glow delay (1 to 5 s in half seconds), or another value such as a light's brightness, as a thin track with a
/// glowing thumb. Vertical in the dial's centre (up is more), horizontal under the dial (right is more). Dragging
/// snaps with a light haptic and commits on release.
struct DelayTrack: View {
    @Binding var delay: Double
    let vertical: Bool
    let length: CGFloat
    var range = Self.range
    var step = 0.5
    let commit: () -> Void

    static let range = 1.0...5.0

    var body: some View {
        let fraction = (delay - range.lowerBound) / (range.upperBound - range.lowerBound)
        let filled = max(5, length * fraction)
        ZStack(alignment: vertical ? .bottom : .leading) {
            Capsule().fill(Theme.line).frame(width: vertical ? 5 : length, height: vertical ? length : 5)
            Capsule().fill(Theme.ink.opacity(0.85)).frame(width: vertical ? 5 : filled, height: vertical ? filled : 5)
            Circle().fill(Theme.ink).frame(width: 12, height: 12)
                .shadow(color: .white.opacity(0.5), radius: 4)
                .offset(x: vertical ? 0 : length * fraction - 6, y: vertical ? 6 - length * fraction : 0)
        }
        .frame(width: vertical ? 40 : length, height: vertical ? length : 20)
        .contentShape(Rectangle())
        .gesture(DragGesture(minimumDistance: 0)
            .onChanged { drag in set(fraction: vertical ? 1 - drag.location.y / length : drag.location.x / length) }
            .onEnded { _ in commit() })
    }

    private func set(fraction: Double) {
        Self.nudge(&delay, to: range.lowerBound + (range.upperBound - range.lowerBound) * fraction, range: range, step: step)
    }

    /// Clamps and snaps to `step` (half seconds for the delay); a light haptic when the value moves.
    static func nudge(_ delay: inout Double, to value: Double, range: ClosedRange<Double> = Self.range, step: Double = 0.5) {
        let snapped = (min(range.upperBound, max(range.lowerBound, value)) / step).rounded() * step
        guard snapped != delay else { return }
        delay = snapped
        NSHapticFeedbackManager.defaultPerformer.perform(.alignment, performanceTime: .now)
    }
}
