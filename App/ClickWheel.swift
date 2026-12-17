import AppKit
import SwiftUI

/// iPod-style click wheel: drag round the ring or scroll to move the highlight, click the centre (or a label) to apply.
/// The ring glows in the active mode's colours. While a glow mode is on, its centre becomes that mode's control:
/// Touch type a vertical slider for the glow delay, Solid colour a button stepping through the palette.
struct ClickWheel: View {
    let modes: [Mode]
    @Binding var selected: Int
    let active: String
    let solidColour: Color
    @Binding var delay: Double
    let commitDelay: () -> Void
    let nextColour: () -> Void
    /// A light's page: the centre is always the bulb, lit in the light's colour (Solid colour steps the colour,
    /// another active mode turns the light off, a highlighted mode not yet on sets it).
    var lightCentre = false
    var turnOff: () -> Void = {}
    let apply: (Int) -> Void

    private let size: CGFloat = 258
    private let hub: CGFloat = 106
    @State private var scrollMonitor: Any?
    @State private var scrollTravel: CGFloat = 0
    @State private var overCentre = false

    private var activeMode: Mode? { modes.first { $0.id == active } }
    private var centreMode: String? { modes[selected].id == active ? active : nil }

    var body: some View {
        TimelineView(.animation(paused: activeMode?.motion != .turn)) { context in
            ZStack {
                glow(at: context.date.timeIntervalSinceReferenceDate)
                Circle().fill(Theme.glassRaised).padding(4)
                ForEach(modes.indices, id: \.self) { label($0) }
                centre.onHover { overCentre = $0 }
            }
        }
        .frame(width: size, height: size)
        .contentShape(Circle())
        .simultaneousGesture(DragGesture(minimumDistance: 3).onChanged(turn))
        .onAppear(perform: watchScroll)
        .onChange(of: active) { stopWatchingScroll(); watchScroll() }
        .onDisappear(perform: stopWatchingScroll)
    }

    @ViewBuilder private func glow(at t: TimeInterval) -> some View {
        if let mode = activeMode {
            let style: AnyShapeStyle = switch mode.motion {
            case .solid: AnyShapeStyle(solidColour)
            case .turn: AnyShapeStyle(AngularGradient(gradient: mode.colours, center: .center, angle: .degrees((t * 24).truncatingRemainder(dividingBy: 360))))
            case .still: AnyShapeStyle(AngularGradient(gradient: mode.colours, center: .center))
            }
            ZStack {
                Circle().strokeBorder(style, lineWidth: 10).blur(radius: 9).opacity(0.75)
                Circle().strokeBorder(style, lineWidth: 2.5).glitchSplit()
            }
        } else {
            Circle().strokeBorder(Theme.line, lineWidth: 2.5).glitchSplit()
        }
    }

    private func label(_ index: Int) -> some View {
        let mode = modes[index]
        let angle = Double(index) / Double(modes.count) * 2 * .pi
        let radius = (size / 2 + hub / 2) / 2 + 2
        let isSelected = index == selected
        return Button { selected = index; apply(index) } label: {
            // Two-word labels wrap so the wider monospaced caps clear the ring.
            PillLabel(title: mode.label.replacingOccurrences(of: " ", with: "\n"), lit: isSelected, dot: mode.id == active, size: 10)
                .fixedSize()
        }
        .buttonStyle(.plain)
        .offset(x: radius * sin(angle), y: -radius * cos(angle))
        .help("Switch to \(mode.label)")
    }

    @ViewBuilder private var centre: some View {
        Group {
            switch centreMode {
            case "touchtype": delaySlider
            case "solid": colourButton
            default: if lightCentre { lightButton } else { applyButton }
            }
        }
        .frame(width: hub, height: hub)
        .background(Theme.glassPanel, in: Circle())
        .overlay(Circle().strokeBorder(Theme.line))
        .contentShape(Circle())
    }

    private var applyButton: some View {
        let mode = modes[selected]
        return Button { apply(selected) } label: {
            VStack(spacing: 3) {
                Text(mode.label).font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.ink)
                Text(mode.id == active ? "ON" : "CLICK TO SET")
                    .font(.system(size: 10, weight: .semibold)).tracking(1.1).foregroundStyle(Theme.mute)
            }
            .frame(width: hub, height: hub)
            .contentShape(Circle())
        }
        .buttonStyle(.plain)
    }

    /// Up is longer: drag on the track (or scroll over the centre) sets how long a pressed key takes to fade back.
    private var delaySlider: some View {
        VStack(spacing: 4) {
            Text(String(format: "%.1f s", delay)).font(.system(size: 14, weight: .semibold).monospacedDigit()).foregroundStyle(Theme.ink)
            DelayTrack(delay: $delay, vertical: true, length: 51, commit: commitDelay)
            Text("FADE").font(.system(size: 9, weight: .semibold)).tracking(1.1).foregroundStyle(Theme.ink)
        }
        .help("How long a pressed key glows")
    }

    private var colourButton: some View {
        bulbButton(colour: solidColour, caption: "NEXT\nCOLOUR", help: "Step to the next solid colour", action: nextColour)
    }

    private var lightButton: some View {
        let mode = modes[selected]
        let on = mode.id == active
        return bulbButton(colour: on ? solidColour : Theme.mute,
                          caption: on ? "TURN\nOFF" : mode.label.uppercased().replacingOccurrences(of: " ", with: "\n"),
                          help: on ? "Turn the light off" : "Switch to \(mode.label)") { on ? turnOff() : apply(selected) }
    }

    private func bulbButton(colour: Color, caption: String, help: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 4) {
                Image(systemName: "lightbulb").font(.system(size: 37, weight: .thin)).foregroundStyle(colour)
                    .glitchSplit()
                    .frame(width: 39, height: 39)
                    .shadow(color: colour.opacity(0.9), radius: 3)
                    .shadow(color: colour.opacity(0.6), radius: 10)
                Text(caption).font(.system(size: 9, weight: .semibold)).tracking(1.1).foregroundStyle(Theme.mute)
                    .multilineTextAlignment(.center)
            }
            .frame(width: hub, height: hub)
            .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .help(help)
    }

    /// Absolute position on the ring picks the nearest mode (0 at the top, clockwise). Drags that start on the
    /// centre belong to it.
    private func turn(_ drag: DragGesture.Value) {
        let start = hypot(drag.startLocation.x - size / 2, drag.startLocation.y - size / 2)
        let dx = drag.location.x - size / 2, dy = drag.location.y - size / 2
        guard start > hub / 2, hypot(dx, dy) > hub / 2 else { return }
        let turn = (atan2(dx, -dy) / (2 * .pi) + 1).truncatingRemainder(dividingBy: 1)
        step(to: Int((turn * Double(modes.count)).rounded()) % modes.count)
    }

    private func step(to index: Int) {
        guard index != selected else { return }
        withAnimation(.snappy(duration: 0.18)) { selected = index }
        NSHapticFeedbackManager.defaultPerformer.perform(.alignment, performanceTime: .now)
    }

    /// Scrolling over the Touch type slider changes the delay; anywhere else it turns the wheel.
    private func watchScroll() {
        scrollMonitor = NSEvent.addLocalMonitorForEvents(matching: .scrollWheel) { event in
            let delta = event.scrollingDeltaY - event.scrollingDeltaX
            scrollTravel += event.hasPreciseScrollingDeltas ? delta : delta * 20
            guard abs(scrollTravel) >= 24 else { return event }
            let up = scrollTravel > 0
            scrollTravel = 0
            if overCentre && modes[selected].id == "touchtype" && active == "touchtype" {
                DelayTrack.nudge(&delay, to: delay + (up ? 0.5 : -0.5))
                commitDelay()
            } else {
                step(to: (selected + (up ? -1 : 1) + modes.count) % modes.count)
            }
            return event
        }
    }

    private func stopWatchingScroll() {
        scrollMonitor.map(NSEvent.removeMonitor)
        scrollMonitor = nil
    }
}
