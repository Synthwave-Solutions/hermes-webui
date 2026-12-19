import CoreGraphics
import Foundation
import ImageIO

// Export the existing PWA artwork in the opaque App Store icon format.
let source = URL(fileURLWithPath: "../../static/apple-touch-icon.png")
let target = URL(fileURLWithPath: "App/Assets.xcassets/AppIcon.appiconset/Icon.png")
let size = 1024
let bounds = CGRect(x: 0, y: 0, width: CGFloat(size), height: CGFloat(size))
guard let imageSource = CGImageSourceCreateWithURL(source as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(imageSource, 0, nil),
      let context = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8,
                              bytesPerRow: size * 4, space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
else { fatalError("Kan het SynthPulse-icoon niet lezen.") }
context.setFillColor(red: 15/255, green: 23/255, blue: 42/255, alpha: 1)
context.fill(bounds)
context.interpolationQuality = .high
context.draw(image, in: bounds)
guard let opaque = context.makeImage(),
      let output = CGImageDestinationCreateWithURL(target as CFURL, "public.png" as CFString, 1, nil)
else { fatalError("Kan het appicoon niet aanmaken.") }
CGImageDestinationAddImage(output, opaque, nil)
guard CGImageDestinationFinalize(output) else { fatalError("Appicoon opslaan mislukt.") }
