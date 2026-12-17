import AppKit
import SwiftUI

/// Menu-bar only (LSUIElement): restores the last LED mode at launch and after wake.
@main
struct LightSwitchApp: App {
    @NSApplicationDelegateAdaptor private var appDelegate: AppDelegate

    var body: some Scene {
        MenuBarExtra {
            MenuContent()
        } label: {
            Image(nsImage: BulbIcon.template)
        }
        .menuBarExtraStyle(.window)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        // preferredColorScheme(.dark) does not reach the MenuBarExtra window's backdrop material, which otherwise
        // turns light grey over a light window and washes out the text. The app is always dark.
        NSApp.appearance = NSAppearance(named: .darkAqua)
        // `LightSwitch --snapshot <file.png> [mode] [colour index] [page]` writes the popover as a PNG and quits (checks
        // and README screenshots without clicking). It shows the saved delay with the given mode, Home Assistant's
        // live lights on the given page (0 is the keyboard), and never changes the lights.
        let arguments = CommandLine.arguments
        if let index = arguments.firstIndex(of: "--snapshot"), arguments.count > index + 1 {
            Task { @MainActor in
                var status = await Ctl.status()
                status.mode = arguments.count > index + 2 ? arguments[index + 2] : "off"
                if arguments.count > index + 3, let colour = Int(arguments[index + 3]) { status.colour = colour }
                let page = arguments.count > index + 4 ? Int(arguments[index + 4]) ?? 0 : 0
                let lights = await Ctl.lights()
                let renderer = ImageRenderer(content: MenuContent(preview: status, lights: lights, page: page).background(Theme.stage))
                renderer.scale = 2
                let png = renderer.nsImage.flatMap { NSBitmapImageRep(data: $0.tiffRepresentation ?? Data()) }?
                    .representation(using: .png, properties: [:])
                try? png?.write(to: URL(filePath: arguments[index + 1]))
                exit(png == nil ? 1 : 0)
            }
            return
        }
        restore()
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { _ in
            self.restore()
        }
    }

    /// `lightswitch://...` from Karabiner, a terminal or lightswitch-ctl itself: the app does the change, so the
    /// mode runs under the app's Input Monitoring grant whoever asked.
    func application(_ application: NSApplication, open urls: [URL]) {
        for url in urls {
            guard let arguments = Ctl.arguments(for: url) else { continue }
            Task { _ = await Ctl.run(arguments: arguments) }
        }
    }

    private func restore() {
        Task { _ = await Ctl.run("restore") }
    }
}
