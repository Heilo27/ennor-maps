import AppKit

func opaque(_ rep: NSBitmapImageRep) -> NSBitmapImageRep {
    let image = rep.cgImage!
    let context = CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
    return NSBitmapImageRep(cgImage: context.makeImage()!)
}

func render(_ size: Int, fullBleed: Bool = false) -> Data {
    let s = CGFloat(size)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)!
    func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: s * x, y: s * y) }
    func rgb(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> NSColor { NSColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: a) }

    let inset = fullBleed ? 0 : s * 0.06
    let rect = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let tile = fullBleed ? NSBezierPath(rect: rect) : NSBezierPath(roundedRect: rect, xRadius: s * 0.22, yRadius: s * 0.22)
    NSGradient(colors: [rgb(16, 42, 61), rgb(26, 86, 92)])!.draw(in: tile, angle: 70)
    tile.addClip()

    if size >= 64 {
        rgb(255, 255, 255, 0.09).setStroke()
        for (cx, cy, base, n) in [(0.18, 0.22, 0.07, 5), (0.88, 0.86, 0.06, 4)] as [(CGFloat, CGFloat, CGFloat, Int)] {
            for i in 0..<n {
                let r = base + CGFloat(i) * 0.075
                let ring = NSBezierPath(ovalIn: NSRect(x: s * (cx - r * 1.25), y: s * (cy - r), width: s * r * 2.5, height: s * r * 2))
                ring.lineWidth = max(1, s * 0.006)
                ring.stroke()
            }
        }
        let route = NSBezierPath()
        route.move(to: p(-0.02, 0.36))
        route.curve(to: p(0.5, 0.17), controlPoint1: p(0.18, 0.12), controlPoint2: p(0.34, 0.30))
        route.lineWidth = s * 0.017
        route.lineCapStyle = .round
        route.setLineDash([s * 0.001, s * 0.038], count: 2, phase: 0)
        rgb(242, 210, 122, 0.85).setStroke()
        route.stroke()
    }

    let center = p(0.5, 0.60)
    let r = s * 0.235
    let tip = p(0.5, 0.17)
    let shadow = NSBezierPath(ovalIn: NSRect(x: tip.x - s * 0.09, y: tip.y - s * 0.03, width: s * 0.18, height: s * 0.06))
    rgb(0, 0, 0, 0.28).setFill()
    shadow.fill()

    let d = center.y - tip.y
    let half = asin(r / d) * 180 / .pi
    let start = -90 + (90 - half)
    let end = 270 - (90 - half)
    let pin = NSBezierPath()
    pin.move(to: tip)
    pin.appendArc(withCenter: center, radius: r, startAngle: start, endAngle: end, clockwise: false)
    pin.close()
    NSGraphicsContext.saveGraphicsState()
    pin.addClip()
    NSGradient(colors: [rgb(248, 224, 150), rgb(214, 168, 72), rgb(170, 118, 40)])!.draw(in: pin.bounds, angle: -60)
    NSGraphicsContext.restoreGraphicsState()
    pin.lineWidth = max(1, s * 0.012)
    rgb(110, 72, 20, 0.7).setStroke()
    pin.stroke()

    let disc = NSBezierPath(ovalIn: NSRect(x: center.x - r * 0.74, y: center.y - r * 0.74, width: r * 1.48, height: r * 1.48))
    rgb(16, 42, 61).setFill()
    disc.fill()

    let star = NSBezierPath()
    let outer = r * 0.64
    let inner = r * 0.27
    for i in 0..<16 {
        let a = (90 + CGFloat(i) * 22.5) * .pi / 180
        let rr = i % 4 == 0 ? outer : (i % 2 == 0 ? outer * 0.68 : inner)
        let pt = NSPoint(x: center.x + rr * cos(a), y: center.y + rr * sin(a))
        if i == 0 { star.move(to: pt) } else { star.line(to: pt) }
    }
    star.close()
    NSGradient(colors: [rgb(255, 250, 235), rgb(236, 214, 160)])!.draw(in: star, angle: -90)
    let core = NSBezierPath(ovalIn: NSRect(x: center.x - r * 0.08, y: center.y - r * 0.08, width: r * 0.16, height: r * 0.16))
    rgb(16, 42, 61).setFill()
    core.fill()

    NSGraphicsContext.restoreGraphicsState()
    return (fullBleed ? opaque(rep) : rep).representation(using: .png, properties: [:])!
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
