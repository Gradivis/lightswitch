import SwiftUI

/// The Razer's modes, in dial order clockwise from the top. `id` is the lightswitch-ctl mode name.
struct Mode: Identifiable, Equatable {
    let id: String
    let label: String
    /// Colours the dial's ring glows in while this mode is on.
    let colours: Gradient
    /// The ring's glow turns (wave), stays still, or shows the solid mode's chosen colour.
    let motion: Motion

    enum Motion { case still, turn, solid }

    /// Modes whose key-press glow fades over the shared delay setting (Random's own glow has a fixed fade).
    var glows: Bool { id != "random" }

    /// Old mode names lightswitch-ctl still accepts (`touchtype` is Touch type on the rainbow base).
    static let legacy = ["touchtype", "cycle"]

    static let rainbow = stride(from: 0.0, through: 1.0, by: 0.05).map { Color(hue: $0, saturation: 1, brightness: 1) }

    /// Hard-edged hue bands, like the keyboard's static rainbow.
    static let bands: Gradient = {
        let count = 8
        return Gradient(stops: (0..<count).flatMap { i -> [Gradient.Stop] in
            let colour = Color(hue: Double(i) / Double(count) * 0.95, saturation: 1, brightness: 1)
            return [.init(color: colour, location: Double(i) / Double(count)), .init(color: colour, location: Double(i + 1) / Double(count))]
        })
    }()

    static let all = [
        Mode(id: "solid", label: "Touch type", colours: bands, motion: .solid),
        Mode(id: "random", label: "Random", colours: Gradient(colors: rainbow.enumerated().map { $0.offset % 4 == 2 ? .white : $0.element }),
             motion: .still),
        Mode(id: "wave", label: "Wave", colours: Gradient(colors: rainbow), motion: .turn),
        Mode(id: "organic", label: "Organic", colours: Gradient(colors: [0.92, 0.08, 0.33, 0.75, 0.92].map { Color(hue: $0, saturation: 0.8, brightness: 1) }),
             motion: .turn),
    ]

    /// Home Assistant light modes, in dial order; each light offers the ones it supports. The ring shows the
    /// light's live colour.
    static let lights = [("solid", "Solid colour"), ("warm", "Warm white"), ("daylight", "Daylight"), ("night", "Night"), ("on", "On")]
        .map { Mode(id: $0.0, label: $0.1, colours: Gradient(colors: []), motion: .solid) }

    static func lights(_ ids: [String]) -> [Mode] { lights.filter { ids.contains($0.id) } }
}
