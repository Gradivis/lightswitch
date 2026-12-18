import SwiftUI

/// Runs the bundled `lightswitch-ctl` (Contents/Resources/bin), one call at a time, off the main thread.
/// `LIGHTSWITCH_DIRECT=1` tells it the app is the caller, so it starts modes itself: they then run under the
/// app's Input Monitoring grant. Every other caller only saves state and asks the app (lightswitch://restore).
enum Ctl {
    static let url = Bundle.main.url(forResource: "lightswitch-ctl", withExtension: nil, subdirectory: "bin")
    private static let queue = DispatchQueue(label: "lightswitch.ctl")
    /// Home Assistant calls go one at a time on their own queue: they can wait on the network, and must never hold
    /// up the keyboard. They never touch state.json, so the two queues cannot clash.
    private static let liveQueue = DispatchQueue(label: "lightswitch.ctl.live")

    struct Result { let ok: Bool; let output: String }

    static func run(_ arguments: String...) async -> Result { await run(arguments: arguments) }

    private static func runNow(_ arguments: [String]) -> Result {
        guard let url else { return Result(ok: false, output: "lightswitch-ctl is missing from the app bundle") }
        let process = Process()
        let pipe = Pipe()
        process.executableURL = url
        process.arguments = arguments
        process.environment = ProcessInfo.processInfo.environment.merging(["LIGHTSWITCH_DIRECT": "1"]) { $1 }
        process.standardOutput = pipe
        process.standardError = pipe
        do { try process.run() } catch { return Result(ok: false, output: error.localizedDescription) }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        let output = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        return Result(ok: process.terminationStatus == 0, output: output)
    }

    /// `lightswitch://next`, `prev`, `restore`, `off` or `mode/<name>`, as ctl arguments; nil for anything else.
    static func arguments(for url: URL) -> [String]? {
        guard url.scheme == "lightswitch", let command = url.host() else { return nil }
        let argument = url.pathComponents.dropFirst().first
        switch command {
        case "next", "prev", "restore", "off": return argument == nil ? [command] : nil
        case "mode": return argument.flatMap { name in
            Mode.all.contains { $0.id == name } || Mode.legacy.contains(name) ? ["mode", name] : nil
        }
        default: return nil
        }
    }

    static func run(arguments: [String]) async -> Result { await run(arguments, on: queue) }

    /// A Home Assistant light command (`mode`, `off`, `colour`, `brightness` with `--device ha:...`).
    static func runLive(_ arguments: String...) async -> Result { await run(arguments, on: liveQueue) }

    private static func run(_ arguments: [String], on queue: DispatchQueue) async -> Result {
        await withCheckedContinuation { continuation in
            queue.async { continuation.resume(returning: runNow(arguments)) }
        }
    }

    /// `lightswitch-ctl lights --json`: the Home Assistant lights and their live state.
    struct Lights: Decodable {
        var configured = false
        var reachable = false
        var error: String?
        var lights: [Light] = []
    }

    struct Light: Decodable, Identifiable {
        let id: String
        let name: String
        let modes: [String]
        var mode: String
        var colour: Int
        let palette: [String]
        var hex: String?
        var brightness: Int?
        let available: Bool
        let error: String?

        var liveColour: Color { hex.map(Color.init(hexString:)) ?? Theme.mute }
    }

    static func lights() async -> Lights {
        let result = await run(["lights", "--json"], on: liveQueue)
        guard result.ok, let data = result.output.data(using: .utf8),
              let lights = try? JSONDecoder().decode(Lights.self, from: data) else {
            return Lights(configured: true, error: result.ok ? "Home Assistant answer not understood" : result.output)
        }
        return lights
    }

    /// The Razer's part of `lightswitch-ctl status --json`.
    struct Status: Decodable {
        var mode = "off"
        var delay = 1.5
        var colour = 0
        var palette: [String] = []
        /// Base choices: the palette's colours, then the rainbow, then dark.
        var colours = 0
        var glitch = false
        var saturation = 100.0
        var running = false
        /// The mode's last log line when it should be running but is not.
        var error: String?

        private var choice: Int { colours > 0 ? colour % colours : colour }
        var isRainbow: Bool { !palette.isEmpty && choice == palette.count }
        var isDark: Bool { !palette.isEmpty && choice > palette.count }

        /// The bulb's colour: the solid colour, white for the rainbow, grey for dark.
        var solidColour: Color {
            if palette.isEmpty || isDark { return Theme.mute }
            return isRainbow ? Theme.ink : Color(hexString: palette[choice])
        }
    }

    static func status() async -> Status {
        let result = await run("status", "--json")
        guard result.ok, let data = result.output.data(using: .utf8),
              let razer = try? JSONDecoder().decode([String: Status].self, from: data)["razer"] else { return Status() }
        return razer
    }
}
