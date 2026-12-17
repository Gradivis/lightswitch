import AppKit

/// A light bulb with short rays at the sides and diagonals and none on top, so the glyph keeps its headroom.
enum BulbIcon {
    /// Strokes the bulb in an 18 x 18 box (y up), scaled to `size`, in the current colour.
    static func draw(size: CGFloat, lineWidth: CGFloat = 1.3) {
        let s = size / 18
        func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: x * s, y: y * s) }
        let path = NSBezierPath()
        path.lineWidth = lineWidth * s
        path.lineCapStyle = .round
        path.lineJoinStyle = .round

        path.move(to: p(7.3, 5.8))
        path.line(to: p(6.04, 6.98))
        path.appendArc(withCenter: p(9, 10.5), radius: 4.6 * s, startAngle: 230, endAngle: -50, clockwise: true)
        path.line(to: p(10.7, 5.8))
        path.move(to: p(7.3, 4.6)); path.line(to: p(10.7, 4.6))
        path.move(to: p(7.9, 3.2)); path.line(to: p(10.1, 3.2))

        for (a, b) in [((0.8, 10.5), (2.7, 10.5)), ((15.3, 10.5), (17.2, 10.5)),
                       ((2.2, 15.1), (3.5, 13.8)), ((15.8, 15.1), (14.5, 13.8)),
                       ((2.2, 5.9), (3.5, 7.2)), ((15.8, 5.9), (14.5, 7.2))] {
            path.move(to: p(a.0, a.1)); path.line(to: p(b.0, b.1))
        }
        path.stroke()
    }

    static let template: NSImage = {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            NSColor.black.setStroke()
            draw(size: 18)
            return true
        }
        image.isTemplate = true
        return image
    }()
}
