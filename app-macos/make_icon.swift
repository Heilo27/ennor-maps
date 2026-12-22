import AppKit

func render(_ size: Int, fullBleed: Bool = false) -> Data {
    let s = CGFloat(size)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8, samplesPerPixel: fullBleed ? 3 : 4, hasAlpha: !fullBleed, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let inset = fullBleed ? 0 : s * 0.06
    let rect = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let tile = fullBleed ? NSBezierPath(rect: rect) : NSBezierPath(roundedRect: rect, xRadius: s * 0.22, yRadius: s * 0.22)
    NSGradient(colors: [NSColor(srgbRed: 0.35, green: 0.60, blue: 0.97, alpha: 1), NSColor(srgbRed: 0.10, green: 0.45, blue: 0.91, alpha: 1)])!.draw(in: tile, angle: -90)
    tile.addClip()
    func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: s * x, y: s * y) }
    let back = NSBezierPath()
    back.move(to: p(0.0, 0.30)); back.line(to: p(0.30, 0.68)); back.line(to: p(0.46, 0.50)); back.line(to: p(0.62, 0.74)); back.line(to: p(1.0, 0.30)); back.close()
    NSColor(white: 1, alpha: 0.55).setFill(); back.fill()
    let front = NSBezierPath()
    front.move(to: p(0.0, 0.0)); front.line(to: p(0.0, 0.28)); front.line(to: p(0.34, 0.60)); front.line(to: p(0.52, 0.38)); front.line(to: p(0.74, 0.62)); front.line(to: p(1.0, 0.30)); front.line(to: p(1.0, 0.0)); front.close()
    NSColor.white.setFill(); front.fill()
    let snow = NSBezierPath()
    snow.move(to: p(0.74, 0.62)); snow.line(to: p(0.66, 0.52)); snow.line(to: p(0.72, 0.54)); snow.line(to: p(0.76, 0.50)); snow.line(to: p(0.82, 0.54)); snow.line(to: p(0.86, 0.52)); snow.close()
    NSColor(srgbRed: 0.10, green: 0.45, blue: 0.91, alpha: 0.35).setFill(); snow.fill()
    let sun = NSBezierPath(ovalIn: NSRect(x: s * 0.66, y: s * 0.74, width: s * 0.13, height: s * 0.13))
    NSColor(white: 1, alpha: 0.9).setFill(); sun.fill()
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

if CommandLine.arguments[1] == "--ios" {
    try! render(1024, fullBleed: true).write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
    exit(0)
}

let dir = CommandLine.arguments[1]
let names: [(String, Int)] = [
    ("icon_16x16", 16), ("icon_16x16@2x", 32), ("icon_32x32", 32), ("icon_32x32@2x", 64),
    ("icon_128x128", 128), ("icon_128x128@2x", 256), ("icon_256x256", 256), ("icon_256x256@2x", 512),
    ("icon_512x512", 512), ("icon_512x512@2x", 1024),
]
for (name, size) in names {
    try! render(size).write(to: URL(fileURLWithPath: "\(dir)/\(name).png"))
}
