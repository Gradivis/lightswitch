import AppKit
import CoreGraphics
import IOKit.hid
import notify
import SwiftUI

/// The menu-bar popover, one page per device: the Razer keyboard first, then any Home Assistant lights, with
/// arrows (and the left and right keys) either side of the wheel to turn the page. Each page has the click wheel,
/// its slider (the glow fade for the keyboard, brightness for a light), then Off and Quit.
struct MenuContent: View {
    @State private var status = Ctl.Status()
    @State private var selected = 0
    @State private var delay = 1.5
    @State private var delayCommit: Task<Void, Never>?
    @State private var saturation = 100.0
    @State private var saturationCommit: Task<Void, Never>?
    @State private var error: String?
    @State private var busy = false
    @State private var canReadKeys = Self.hasInputMonitoring
    @State private var changeToken: Int32 = NOTIFY_TOKEN_INVALID
    @State private var lights = Ctl.Lights()
    @State private var pager = Pager(ids: [Self.razer])
    @State private var lightSelected = 0
    @State private var lightError: String?
    @State private var lightBusy = false
    @State private var brightness = 100.0
    @State private var keyMonitor: Any?
    private let preview: Bool

    static let razer = "razer"
    /// The Home Assistant page while it has no lights to show (not reachable, or none found).
    static let homeAssistant = "ha"

    init(preview: Ctl.Status? = nil, lights: Ctl.Lights? = nil, page: Int = 0) {
        self.preview = preview != nil
        if let preview {
            _status = State(initialValue: preview)
            _delay = State(initialValue: preview.delay)
            _saturation = State(initialValue: preview.saturation)
            _selected = State(initialValue: Mode.all.firstIndex { $0.id == preview.mode } ?? 0)
        }
        if let lights {
            var pager = Pager(ids: Self.pageIDs(lights))
            pager.turn(page)
            _lights = State(initialValue: lights)
            _pager = State(initialValue: pager)
            let light = lights.lights.first { $0.id == pager.current }
            _lightSelected = State(initialValue: Self.lightModes(light).firstIndex { $0.id == light?.mode } ?? 0)
            _brightness = State(initialValue: Double(light?.brightness ?? 100))
        }
    }

    private var activeMode: Mode? { Mode.all.first { $0.id == status.mode } }

    /// The saved mode is not running (it failed to start, or its process died): say so rather than look fine.
    private var notRunning: String? {
        guard !preview, activeMode != nil, !status.running else { return nil }
        return "\(activeMode?.label ?? status.mode) is not running" + (status.error.map { ": \($0)" } ?? "")
    }

    var body: some View {
        VStack(spacing: 14) {
            HStack {
                Text("LIGHTSWITCH").font(.system(size: 11, weight: .semibold)).tracking(1.4).foregroundStyle(Theme.mute)
                    .glitchSplit()
                Spacer()
                Text(pageName).font(.system(size: 12)).foregroundStyle(Theme.mute).lineLimit(1)
                if pager.isPaged {
                    Text(pager.label).font(.system(size: 10, design: .monospaced)).foregroundStyle(Theme.mute)
                }
            }
            HStack(spacing: 0) {
                if pager.isPaged { arrow(-1) }
                if onRazer { razerWheel } else { lightWheel }
                if pager.isPaged { arrow(1) }
            }
            if onRazer { razerControls } else { lightControls }
        }
        .padding(16)
        .frame(width: 345)
        // The MenuBarExtra window's system material is the blurred glass backdrop, as in LightPod; the tint keeps it
        // dark whatever is behind.
        .background(Theme.glassTint)
        .environment(\.colorScheme, .dark)
        .preferredColorScheme(.dark)
        .task {
            guard !preview else { return }
            async let keyboard: Void = refresh()
            async let homeAssistant: Void = refreshLights()
            _ = await (keyboard, homeAssistant)
        }
        // lightswitch-ctl posts this whenever it saves state (next/prev from PgUp/PgDn, a terminal, the app itself).
        .onAppear {
            guard !preview else { return }
            notify_register_dispatch("lightswitch.state-changed", &changeToken, .main) { _ in Task { await refresh() } }
            watchArrowKeys()
        }
        .onDisappear {
            notify_cancel(changeToken)
            keyMonitor.map(NSEvent.removeMonitor)
            keyMonitor = nil
        }
    }

    // MARK: Pages

    private var onRazer: Bool { pager.current == Self.razer || pager.current == nil }
    private var light: Ctl.Light? { lights.lights.first { $0.id == pager.current } }
    private var pageName: String { onRazer ? "Razer BlackWidow Elite" : light?.name ?? "Home Assistant" }

    private static func pageIDs(_ lights: Ctl.Lights) -> [String] {
        guard lights.configured else { return [razer] }
        return [razer] + (lights.lights.isEmpty ? [homeAssistant] : lights.lights.map(\.id))
    }

    /// A thin white chevron with the RGB split and a soft glow, like the bulb.
    private func arrow(_ step: Int) -> some View {
        Button { turnPage(step) } label: {
            Image(systemName: step < 0 ? "chevron.left" : "chevron.right")
                .font(.system(size: 22, weight: .thin)).foregroundStyle(Theme.ink)
                .glitchSplit()
                .shadow(color: .white.opacity(0.6), radius: 4)
                .frame(width: 26, height: 60)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(step < 0 ? "Previous device" : "Next device")
    }

    private func turnPage(_ step: Int) {
        pager.turn(step)
        lightError = nil
        syncLight()
        if !onRazer && !preview { Task { await refreshLights() } }
    }

    /// Left and right turn the page while the panel is open.
    private func watchArrowKeys() {
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            guard pager.isPaged, [123, 124].contains(event.keyCode) else { return event }
            turnPage(event.keyCode == 123 ? -1 : 1)
            return nil
        }
    }

    // MARK: Razer page (unchanged from the single-device panel)

    private var razerWheel: some View {
        ClickWheel(modes: Mode.all, selected: $selected, active: status.mode, solidColour: status.solidColour,
                   solidRing: status.isRainbow ? AnyShapeStyle(AngularGradient(gradient: Mode.bands, center: .center)) : nil,
                   nextColour: nextColour) { set(Mode.all[$0].id) }
            .disabled(busy)
            .scanlineFlicker(active: activeMode != nil && notRunning == nil, in: Circle())
    }

    @ViewBuilder private var razerControls: some View {
        if activeMode?.glows == true { delaySlider }
        if activeMode != nil { saturationSlider }
        // Opening the keyboard's control interface (a mouse-usage HID collection) needs Input Monitoring,
        // so every mode does, not only the key glow.
        if !canReadKeys && !preview {
            VStack(spacing: 4) {
                Button("Allow Input Monitoring to drive the keyboard", action: requestInputMonitoring)
                    .buttonStyle(.plain).font(.system(size: 12)).foregroundStyle(Theme.ink)
                Text("No prompt? Quit System Settings fully, reopen it, and add LightSwitch under Input Monitoring.")
                    .font(.system(size: 11)).foregroundStyle(Theme.mute).multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        if let error = error ?? notRunning { notice(error) }
        HStack {
            pill(status.mode == "off" ? "OFF" : "TURN OFF", lit: status.mode == "off") { set("off") }
                .disabled(busy)
            Spacer()
            Button(action: toggleGlitch) { PillLabel(title: "GLITCH", lit: status.glitch, dot: status.glitch, size: 11) }
                .buttonStyle(.plain)
                .help(status.glitch ? "Key presses flicker in neon colours: click to turn off"
                                    : "Make key presses flicker in neon colours (FADE sets the speed)")
            Spacer()
            pill("QUIT", lit: false) { NSApplication.shared.terminate(nil) }
        }
    }

    private func toggleGlitch() {
        guard !preview else { return }
        status.glitch.toggle()
        let on = status.glitch
        Task { _ = await Ctl.run("glitch", on ? "on" : "off") }
    }

    /// The shared glow delay, compact, under the dial. With Glitch on it also sets how fast the flicker steps.
    private var delaySlider: some View {
        HStack(spacing: 10) {
            sliderLabel("FADE")
            DelayTrack(delay: $delay, vertical: false, length: 190, commit: commitDelay)
            Text(String(format: "%.1f s", delay)).font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.ink)
                .frame(width: 41, alignment: .trailing)
        }
        .help(status.glitch ? "How long a pressed key glows, and how fast the glitch flickers" : "How long a pressed key glows")
    }

    /// How strong every mode's colours are: 100% as designed, 0% white.
    private var saturationSlider: some View {
        HStack(spacing: 10) {
            sliderLabel("COLOUR")
            DelayTrack(delay: $saturation, vertical: false, length: 190, range: 0...100, step: 5, commit: commitSaturation)
            Text("\(Int(saturation))%").font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.ink)
                .frame(width: 41, alignment: .trailing)
        }
        .help("Colour saturation: 100% full colour, 0% white")
    }

    private func sliderLabel(_ text: String) -> some View {
        Text(text).font(.system(size: 10, weight: .semibold)).tracking(1.2).foregroundStyle(Theme.ink)
            .frame(width: 52, alignment: .leading)
    }

    /// Sends the saturation once dragging settles, as the delay does.
    private func commitSaturation() {
        guard !preview else { return }
        saturationCommit?.cancel()
        let value = Int(saturation)
        saturationCommit = Task {
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled else { return }
            _ = await Ctl.run("saturation", String(value))
            saturationCommit = nil
        }
    }

    // MARK: Light page

    private static func lightModes(_ light: Ctl.Light?) -> [Mode] {
        let modes = Mode.lights(light?.modes ?? [])
        return modes.isEmpty ? Array(Mode.lights.prefix(4)) : modes
    }

    private var lightUsable: Bool { lights.reachable && light?.available == true }
    private var lightOff: Bool { light.map { $0.mode == "off" } ?? true }

    private var lightNotice: String? {
        if !lights.reachable { return lights.error ?? "Home Assistant not reachable" }
        guard let light else { return "No lights found in Home Assistant" }
        if !light.available { return "\(light.name): \(light.error ?? "unavailable")" }
        return lightError
    }

    private var lightWheel: some View {
        let modes = Self.lightModes(light)
        return ClickWheel(modes: modes, selected: $lightSelected, active: light?.mode ?? "off",
                          solidColour: light?.liveColour ?? Theme.mute, nextColour: nextLightColour, lightCentre: true, turnOff: { setLight("off") }) { setLight(modes[$0].id) }
            .disabled(lightBusy || !lightUsable)
            .scanlineFlicker(active: lightUsable && !lightOff, in: Circle())
            .id(pager.current)
    }

    @ViewBuilder private var lightControls: some View {
        if lightUsable && !lightOff { brightnessSlider }
        if let text = lightNotice { notice(text) }
        HStack {
            pill(lightOff ? "OFF" : "TURN OFF", lit: lightOff) { setLight("off") }
                .disabled(lightBusy || !lightUsable)
            Spacer()
            pill("QUIT", lit: false) { NSApplication.shared.terminate(nil) }
        }
    }

    private var brightnessSlider: some View {
        HStack(spacing: 10) {
            Text("BRIGHT").font(.system(size: 10, weight: .semibold)).tracking(1.2).foregroundStyle(Theme.ink)
            DelayTrack(delay: $brightness, vertical: false, length: 190, range: 5...100, step: 5, commit: commitBrightness)
            Text("\(Int(brightness))%").font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.ink)
                .frame(width: 41, alignment: .trailing)
        }
    }

    private func syncLight() {
        let modes = Self.lightModes(light)
        lightSelected = modes.firstIndex { $0.id == light?.mode } ?? min(lightSelected, modes.count - 1)
        brightness = Double(light?.brightness ?? 100)
    }

    private func refreshLights() async {
        lights = await Ctl.lights()
        pager.update(Self.pageIDs(lights))
        syncLight()
    }

    private func setLight(_ mode: String) {
        guard !preview, let id = light?.id else { return }
        lightBusy = true
        Task {
            let result = mode == "off" ? await Ctl.runLive("off", "--device", id)
                                       : await Ctl.runLive("mode", mode, "--device", id)
            lightError = result.ok ? nil : result.output
            await refreshLights()
            lightBusy = false
        }
    }

    private func nextLightColour() {
        guard !preview, let index = lights.lights.firstIndex(where: { $0.id == pager.current }) else { return }
        var light = lights.lights[index]
        guard !light.palette.isEmpty else { return }
        light.colour = (light.colour + 1) % light.palette.count
        light.hex = light.palette[light.colour]
        lights.lights[index] = light
        Task {
            let result = await Ctl.runLive("colour", "next", "--device", light.id)
            lightError = result.ok ? nil : result.output
        }
    }

    private func commitBrightness() {
        guard !preview, let id = light?.id else { return }
        let value = Int(brightness)
        Task {
            let result = await Ctl.runLive("brightness", String(value), "--device", id)
            lightError = result.ok ? nil : result.output
        }
    }

    // MARK: Shared

    private func notice(_ text: String) -> some View {
        Text(text).font(.system(size: 12)).foregroundStyle(Theme.red)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func pill(_ title: String, lit: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) { PillLabel(title: title, lit: lit, size: 11) }
        .buttonStyle(.plain)
    }

    private func refresh() async {
        status = await Ctl.status()
        if delayCommit == nil { delay = status.delay }
        if saturationCommit == nil { saturation = status.saturation }
        canReadKeys = Self.hasInputMonitoring
        if let index = Mode.all.firstIndex(where: { $0.id == status.mode }) { selected = index }
    }

    static var hasInputMonitoring: Bool { IOHIDCheckAccess(kIOHIDRequestTypeListenEvent) == kIOHIDAccessTypeGranted }

    /// Asks through both the HID and the event-tap routes (the HID one is what opening the device checks),
    /// from the front: a menu-bar-only app otherwise asks from the background.
    private func requestInputMonitoring() {
        NSApp.activate()
        _ = IOHIDRequestAccess(kIOHIDRequestTypeListenEvent)
        _ = CGRequestListenEventAccess()
        canReadKeys = Self.hasInputMonitoring
    }

    /// Sends the delay once dragging or scrolling settles, so a sweep is one ctl call.
    private func commitDelay() {
        guard !preview else { return }
        delayCommit?.cancel()
        let value = delay
        delayCommit = Task {
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled else { return }
            _ = await Ctl.run("delay", String(value))
            delayCommit = nil
        }
    }

    private func nextColour() {
        guard !preview, status.colours > 0 else { return }
        status.colour = (status.colour + 1) % status.colours
        Task { _ = await Ctl.run("colour", "next") }
    }

    private func set(_ mode: String) {
        busy = true
        Task {
            let result = mode == "off" ? await Ctl.run("off") : await Ctl.run("mode", mode)
            error = result.ok ? nil : result.output
            await refresh()
            busy = false
        }
    }
}
