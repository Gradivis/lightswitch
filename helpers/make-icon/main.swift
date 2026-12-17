import AppKit

// Writes the 1024 px app icon (the menu-bar bulb, warm white on a near-black squircle) to argv[1].
// Built together with App/BulbIcon.swift by scripts/build-app.sh.
let side: CGFloat = 1024
let image = NSImage(size: NSSize(width: side, height: side), flipped: false) { rect in
    let inset = rect.insetBy(dx: 100, dy: 100)
    NSColor(srgbRed: 0.043, green: 0.051, blue: 0.047, alpha: 1).setFill()
    NSBezierPath(roundedRect: inset, xRadius: 185, yRadius: 185).fill()
    let ctx = NSGraphicsContext.current!.cgContext
    ctx.translateBy(x: inset.minX + 80, y: inset.minY + 80)
    ctx.setShadow(offset: .zero, blur: 60, color: NSColor(srgbRed: 1, green: 0.78, blue: 0.4, alpha: 0.9).cgColor)
    NSColor(srgbRed: 1, green: 0.95, blue: 0.86, alpha: 1).setStroke()
    BulbIcon.draw(size: inset.width - 160, lineWidth: 1.1)
    return true
}
let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
