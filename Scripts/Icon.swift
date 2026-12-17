import AppKit

let folder = URL(fileURLWithPath: "build/Switch.iconset")
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
  for scale in 1...2 {
    let n = size * scale
    let rep = NSBitmapImageRep(
      bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n, bitsPerSample: 8, samplesPerPixel: 4,
      hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let t = NSAffineTransform()
    t.scale(by: CGFloat(n) / 512)
    t.concat()
    let tile = NSBezierPath(
      roundedRect: NSRect(x: 39, y: 39, width: 434, height: 434), xRadius: 98, yRadius: 98)
    NSGradient(
      starting: NSColor(srgbRed: 0.09, green: 0.76, blue: 0.69, alpha: 1),
      ending: NSColor(srgbRed: 0.02, green: 0.30, blue: 0.41, alpha: 1))!.draw(in: tile, angle: 255)
    for y in [139, 277] {
      let top = y > 200
      NSColor.white.withAlphaComponent(top ? 1 : 0.27).setFill()
      NSBezierPath(
        roundedRect: NSRect(x: 107, y: y, width: 298, height: 96), xRadius: 48, yRadius: 48
      ).fill()
      (top ? NSColor(srgbRed: 0.02, green: 0.53, blue: 0.54, alpha: 1) : NSColor.white).setFill()
      NSBezierPath(ovalIn: NSRect(x: top ? 322 : 121, y: y + 14, width: 68, height: 68)).fill()
    }
    NSGraphicsContext.restoreGraphicsState()
    let file = "icon_\(size)x\(size)" + (scale == 2 ? "@2x" : "") + ".png"
    try rep.representation(using: .png, properties: [:])!.write(
      to: folder.appendingPathComponent(file))
  }
}
