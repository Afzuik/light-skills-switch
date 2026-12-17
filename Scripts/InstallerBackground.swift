import AppKit

for scale in [1, 2] {
  let size = NSSize(width: 640, height: 380)
  let rep = NSBitmapImageRep(
    bitmapDataPlanes: nil, pixelsWide: 640*scale, pixelsHigh: 380*scale, bitsPerSample: 8,
    samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
    bytesPerRow: 0, bitsPerPixel: 0)!
  NSGraphicsContext.saveGraphicsState()
  NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
  let transform = NSAffineTransform()
  transform.scale(by: CGFloat(scale))
  transform.concat()
  let teal = NSColor(srgbRed: 0.025, green: 0.51, blue: 0.52, alpha: 1)
  let ink = NSColor(srgbRed: 0.04, green: 0.21, blue: 0.25, alpha: 1)
  let pale = NSColor(srgbRed: 0.89, green: 0.97, blue: 0.96, alpha: 1)
  NSGradient(starting: pale, ending: .white)!.draw(in: NSRect(origin:.zero,size:size), angle: 90)
  func label(_ text:String, _ y:CGFloat, _ pt:CGFloat, _ weight:NSFont.Weight, _ color:NSColor) {
    let attrs: [NSAttributedString.Key:Any] = [.font:NSFont.systemFont(ofSize:pt,weight:weight),.foregroundColor:color]
    let str = text as NSString
    str.draw(at:NSPoint(x:(640-str.size(withAttributes:attrs).width)/2,y:y),withAttributes:attrs)
  }
  label("Light Skills Switch", 307, 28, .bold, ink)
  label("将「技能开关」拖入右侧的「应用程序」文件夹", 273, 15, .medium, ink)
  let arrow = NSBezierPath()
  arrow.move(to: NSPoint(x: 280,y: 186))
  arrow.line(to: NSPoint(x: 360,y: 186))
  arrow.move(to: NSPoint(x: 343,y: 203))
  arrow.line(to: NSPoint(x: 360,y: 186))
  arrow.line(to: NSPoint(x: 343,y: 169))
  arrow.lineWidth = 5
  arrow.lineCapStyle = .round
  arrow.lineJoinStyle = .round
  teal.setStroke()
  arrow.stroke()
  label("macOS 14+     ·     Apple Silicon  /  Intel", 30, 12, .medium, ink.withAlphaComponent(0.72))
  NSGraphicsContext.restoreGraphicsState()
  rep.size = size
  try rep.representation(using:.tiff,properties:[:])!.write(to:URL(fileURLWithPath:"build/install-\(scale).tiff"))
}
