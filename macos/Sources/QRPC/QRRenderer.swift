import CoreImage
import CoreImage.CIFilterBuiltins
import CoreText
import Foundation
import ImageIO
import UniformTypeIdentifiers

struct RenderedQR: Sendable {
    let png: Data
    let svg: Data
}

enum QRRenderer {
    enum Failure: LocalizedError {
        case empty, tooLong, capacity, render, logo

        var errorDescription: String? {
            switch self {
            case .empty: "Enter text to generate a QR code."
            case .tooLong: "Text is too long for a single QR code."
            case .capacity: "Too much data for the selected error correction level."
            case .render: "Could not render the QR code."
            case .logo: "Could not read the logo image."
            }
        }
    }

    private static let context = CIContext(options: [.useSoftwareRenderer: true])

    static func render(text: String, level: ErrorCorrectionLevel, style: QrStyle, size: Int = 1024) throws -> RenderedQR {
        guard !text.isEmpty else { throw Failure.empty }
        guard text.utf8.count <= qrMaxBytes else { throw Failure.tooLong }
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(text.utf8)
        filter.correctionLevel = style.hasLogo ? "H" : level.rawValue
        guard let image = filter.outputImage else { throw Failure.capacity }
        let width = Int(image.extent.width)
        var pixels = [UInt8](repeating: 255, count: width * width)
        context.render(image, toBitmap: &pixels, rowBytes: width, bounds: image.extent, format: .L8, colorSpace: nil)

        // The rendered bitmap starts at the top and includes a one-module white border.
        let count = width - 2
        let canvas = try Canvas(size: size, style: style)
        canvas.frame()
        let unit = canvas.qrBox.width / CGFloat(count + 8)
        let origin = canvas.qrBox.insetBy(dx: 4 * unit, dy: 4 * unit).origin
        let transform = CGAffineTransform(a: unit, b: 0, c: 0, d: unit, tx: origin.x, ty: origin.y)
        let modules = CGMutablePath()
        let logoSpan = max(5, Int(Double(count) * 0.21) | 1)
        func active(_ x: Int, _ y: Int) -> Bool {
            guard x >= 0, y >= 0, x < count, y < count else { return false }
            if (x < 7 && (y < 7 || y >= count - 7)) || (x >= count - 7 && y < 7) { return false }
            if style.hasLogo && style.logoShape == .rounded &&
                abs(x - count / 2) <= logoSpan / 2 && abs(y - count / 2) <= logoSpan / 2 { return false }
            return pixels[(y + 1) * width + x + 1] < 128
        }
        for y in 0..<count {
            try Task.checkCancellation()
            for x in 0..<count where active(x, y) {
                let box = CGRect(x: x, y: y, width: 1, height: 1)
                switch style.moduleStyle {
                case .square:
                    modules.addRect(box)
                case .rounded:
                    modules.addRoundedRect(in: box.insetBy(dx: 0.045, dy: 0.045), cornerWidth: 0.26, cornerHeight: 0.26)
                case .dots:
                    modules.addEllipse(in: box.insetBy(dx: 0.035, dy: 0.035))
                case .diamond:
                    modules.move(to: CGPoint(x: box.midX, y: box.minY))
                    modules.addLine(to: CGPoint(x: box.maxX, y: box.midY))
                    modules.addLine(to: CGPoint(x: box.midX, y: box.maxY))
                    modules.addLine(to: CGPoint(x: box.minX, y: box.midY))
                    modules.closeSubpath()
                case .classy:
                    modules.addLeaf(box.insetBy(dx: 0.04, dy: 0.04), radii: [0.05, 0.45, 0.05, 0.45])
                case .fluid:
                    let t = active(x, y - 1), r = active(x + 1, y), b = active(x, y + 1), l = active(x - 1, y)
                    modules.addLeaf(box, radii: [t || l, t || r, b || r, b || l].map { $0 ? 0 : 0.47 })
                case .horizontal, .vertical:
                    let horizontal = style.moduleStyle == .horizontal
                    let dx = horizontal ? 1 : 0, dy = 1 - dx
                    if active(x - dx, y - dy) { continue }
                    var run = 1
                    while active(x + dx * run, y + dy * run) { run += 1 }
                    let bar = CGRect(x: x, y: y, width: horizontal ? run : 1, height: horizontal ? 1 : run)
                    let inset = bar.insetBy(dx: horizontal ? 0.03 : 0.08, dy: horizontal ? 0.08 : 0.03)
                    modules.addRoundedRect(in: inset, cornerWidth: 0.42, cornerHeight: 0.42)
                }
            }
        }
        let grid = CGMutablePath()
        grid.addPath(modules, transform: transform)
        canvas.fill(grid)

        let eyes = CGMutablePath()
        for (x, y, tip) in [(0, 0, 2), (count - 7, 0, 3), (0, count - 7, 1)] {
            let outer = CGRect(x: x, y: y, width: 7, height: 7)
            let radii: [CGFloat] = switch style.eyeStyle {
            case .square: [0, 0, 0]
            case .rounded: [1.65, 0.95, 0.78]
            case .circle: [3.5, 2.5, 1.5]
            case .extraRounded: [2.45, 1.65, 1.5]
            case .leaf: [2.25, 1.45, 1.1]
            case .frameDot: [1.15, 0.55, 1.5]
            }
            for (i, radius) in radii.enumerated() {
                let box = outer.insetBy(dx: CGFloat(i), dy: CGFloat(i))
                if style.eyeStyle == .leaf {
                    var corners = Array(repeating: radius, count: 4)
                    corners[tip] = 0.15
                    eyes.addLeaf(box, radii: corners)
                } else {
                    eyes.addRoundedRect(in: box, cornerWidth: radius, cornerHeight: radius)
                }
            }
        }
        let finders = CGMutablePath()
        finders.addPath(eyes, transform: transform)
        canvas.fill(finders, color: style.eyeColor, evenOdd: true)
        if style.hasLogo {
            try canvas.logo(width: CGFloat(logoSpan) * unit)
        }
        return try canvas.output()
    }
}

private extension CGMutablePath {
    func addLeaf(_ r: CGRect, radii: [CGFloat]) {
        move(to: CGPoint(x: r.minX + radii[0], y: r.minY))
        addLine(to: CGPoint(x: r.maxX - radii[1], y: r.minY))
        addQuadCurve(to: CGPoint(x: r.maxX, y: r.minY + radii[1]), control: CGPoint(x: r.maxX, y: r.minY))
        addLine(to: CGPoint(x: r.maxX, y: r.maxY - radii[2]))
        addQuadCurve(to: CGPoint(x: r.maxX - radii[2], y: r.maxY), control: CGPoint(x: r.maxX, y: r.maxY))
        addLine(to: CGPoint(x: r.minX + radii[3], y: r.maxY))
        addQuadCurve(to: CGPoint(x: r.minX, y: r.maxY - radii[3]), control: CGPoint(x: r.minX, y: r.maxY))
        addLine(to: CGPoint(x: r.minX, y: r.minY + radii[0]))
        addQuadCurve(to: CGPoint(x: r.minX + radii[0], y: r.minY), control: CGPoint(x: r.minX, y: r.minY))
        closeSubpath()
    }
}

private extension CGPath {
    var svgPath: String {
        var path = ""
        func number(_ x: CGFloat) -> String {
            String(Double((x * 100).rounded()) / 100)
        }
        func point(_ p: CGPoint) -> String { "\(number(p.x)) \(number(p.y))" }
        applyWithBlock { item in
            let p = item.pointee.points
            switch item.pointee.type {
            case .moveToPoint: path += "M\(point(p[0]))"
            case .addLineToPoint: path += "L\(point(p[0]))"
            case .addQuadCurveToPoint: path += "Q\(point(p[0])) \(point(p[1]))"
            case .addCurveToPoint: path += "C\(point(p[0])) \(point(p[1])) \(point(p[2]))"
            case .closeSubpath: path += "Z"
            @unknown default: break
            }
        }
        return path
    }
}

// Both outputs use the same paths in a top-left-origin, 1000-unit-wide viewport.
private final class Canvas {
    let style: QrStyle
    let context: CGContext
    let qrBox: CGRect
    private let bounds: CGRect
    private var svg: String

    init(size: Int, style: QrStyle) throws {
        // These values go directly into SVG attributes.
        let colors = [style.fgColor, style.fgColor2, style.eyeColor, style.bgColor]
        guard colors.allSatisfy({ color in
            color.first == "#" && (color.count == 4 || color.count == 7) && color.dropFirst().allSatisfy(\.isHexDigit)
        }) else { throw QRRenderer.Failure.render }
        self.style = style
        let height = style.frameStyle.hasLabel ? 1190 : 1000
        bounds = CGRect(x: 0, y: 0, width: 1000, height: height)
        let inset = style.frameStyle == .none ? 0.0 : 60.0
        let top = style.frameStyle == .bannerTop ? 190 : 0
        qrBox = CGRect(x: 0, y: top, width: 1000, height: 1000).insetBy(dx: inset, dy: inset)
        guard (1...4096).contains(size),
              let space = CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: size, height: Int((bounds.height * CGFloat(size) / 1000).rounded()),
                                  bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { throw QRRenderer.Failure.render }
        context = ctx
        ctx.translateBy(x: 0, y: CGFloat(ctx.height))
        ctx.scaleBy(x: CGFloat(size) / 1000, y: -CGFloat(ctx.height) / bounds.height)
        svg = """
        <svg xmlns="http://www.w3.org/2000/svg" width="\(size)" height="\(ctx.height)" viewBox="0 0 1000 \(height)">
        <defs><linearGradient id="fg" x2="100%" y2="100%">
        <stop stop-color="\(style.fgColor)"/><stop offset="1" stop-color="\(style.fgColor2)"/>
        </linearGradient></defs>
        """
    }

    func fill(_ path: CGPath, color: String? = nil, evenOdd: Bool = false) {
        let rule: CGPathFillRule = evenOdd ? .evenOdd : .winding
        context.addPath(path)
        if let color = color ?? (style.fgColor == style.fgColor2 ? style.fgColor : nil) {
            context.setFillColor(RGBColor(hex: color).cgColor)
            context.fillPath(using: rule)
            svg += #"<path fill="\#(color)" fill-rule="\#(evenOdd ? "evenodd" : "nonzero")" d="\#(path.svgPath)"/>"#
        } else {
            let rect = path.boundingBoxOfPath
            let colors = [RGBColor(hex: style.fgColor).cgColor, RGBColor(hex: style.fgColor2).cgColor]
            let gradient = CGGradient(colorsSpace: context.colorSpace, colors: colors as CFArray, locations: nil)!
            context.saveGState()
            context.clip(using: rule)
            context.drawLinearGradient(gradient, start: rect.origin, end: CGPoint(x: rect.maxX, y: rect.maxY), options: [])
            context.restoreGState()
            svg += #"<path fill="url(#fg)" d="\#(path.svgPath)"/>"#
        }
    }

    private func stroke(_ path: CGPath, width: CGFloat) {
        fill(path.copy(strokingWithWidth: width, lineCap: .round, lineJoin: .round, miterLimit: 1), color: style.eyeColor)
    }

    private func rounded(_ box: CGRect, _ r: CGFloat) -> CGPath {
        CGPath(roundedRect: box, cornerWidth: r, cornerHeight: r, transform: nil)
    }

    func frame() {
        if style.frameStyle != .badge {
            fill(CGPath(rect: bounds, transform: nil), color: style.bgColor)
        }
        let contrast = RGBColor.contrastTextHex(for: style.fgColor)
        switch style.frameStyle {
        case .none: break
        case .simple, .bannerTop, .bannerBottom:
            stroke(rounded(qrBox.insetBy(dx: -28, dy: -28), 52), width: 14)
            if style.frameStyle.hasLabel {
                let box = CGRect(x: 32, y: style.frameStyle == .bannerTop ? 24 : 1014, width: 936, height: 152)
                fill(rounded(box, 76))
                caption(y: box.midY, color: contrast)
            }
        case .corners:
            let path = CGMutablePath()
            for x in [38, 962] {
                for y in [38, 962] {
                    let dx = x == 38 ? 1 : -1, dy = y == 38 ? 1 : -1
                    path.move(to: CGPoint(x: x, y: y + dy * 140))
                    path.addLine(to: CGPoint(x: x, y: y + dy * 48))
                    path.addQuadCurve(to: CGPoint(x: x + dx * 48, y: y), control: CGPoint(x: x, y: y))
                    path.addLine(to: CGPoint(x: x + dx * 140, y: y))
                }
            }
            stroke(path, width: 22)
        case .badge:
            fill(rounded(bounds, 75))
            fill(rounded(qrBox.insetBy(dx: -12, dy: -12), 50), color: style.bgColor)
            caption(y: 1071, color: contrast)
        case .polaroid:
            stroke(rounded(bounds.insetBy(dx: 25, dy: 25), 40), width: 6)
            caption(y: 1060, color: style.fgColor)
        }
    }

    private func caption(y: CGFloat, color: String) {
        let invalid = CharacterSet.controlCharacters.union(CharacterSet(charactersIn: "\u{FFFE}\u{FFFF}"))
        let clean = style.frameText.components(separatedBy: invalid).joined(separator: " ")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let text = clean.isEmpty ? "SCAN ME" : String(clean.prefix(28))
        let attributes: [NSAttributedString.Key: Any] = [
            .font: CTFontCreateWithName("HelveticaNeue-Bold" as CFString, 68, nil),
            .foregroundColor: RGBColor(hex: color).cgColor
        ]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attributes))
        let box = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
        let scale = min(1, 840 / max(1, box.width))
        let baseline = y + box.midY * scale
        context.saveGState()
        context.translateBy(x: 500, y: baseline)
        context.scaleBy(x: scale, y: -scale)
        context.textPosition = CGPoint(x: -box.midX, y: 0)
        CTLineDraw(line, context)
        context.restoreGState()
        let escaped = text.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
        svg += """
        <text x="500" y="\(baseline)" text-anchor="middle" fill="\(color)" font-weight="700"
              font-family="Helvetica Neue,Arial,sans-serif" font-size="\(68 * scale)">\(escaped)</text>
        """
    }

    func logo(width: CGFloat) throws {
        let center = CGPoint(x: qrBox.midX, y: qrBox.midY)
        let box = CGRect(x: center.x - width / 2, y: center.y - width / 2, width: width, height: width)
        let radius = style.logoShape == .circle ? width / 2 : width * 0.22
        fill(rounded(box, radius), color: style.bgColor)
        if style.logoWifi {
            let base = CGPoint(x: center.x, y: center.y + width * 0.24)
            let path = CGMutablePath()
            for fraction in [0.20, 0.36, 0.52] {
                path.move(to: CGPoint(x: base.x - width * fraction * sin(0.8), y: base.y - width * fraction * cos(0.8)))
                path.addArc(center: base, radius: width * fraction, startAngle: -.pi / 2 - 0.8,
                            endAngle: -.pi / 2 + 0.8, clockwise: false)
            }
            stroke(path, width: width * 0.085)
            let dot = CGRect(origin: base, size: .zero).insetBy(dx: -width * 0.07, dy: -width * 0.07)
            fill(CGPath(ellipseIn: dot, transform: nil), color: style.eyeColor)
        } else {
            guard let png = style.logoPNG, let src = CGImageSourceCreateWithData(png as CFData, nil),
                  let image = CGImageSourceCreateImageAtIndex(src, 0, nil) else { throw QRRenderer.Failure.logo }
            let scale = width * 0.80 / CGFloat(max(image.width, image.height))
            let rect = CGRect(origin: center, size: .zero)
                .insetBy(dx: -CGFloat(image.width) * scale / 2, dy: -CGFloat(image.height) * scale / 2)
            let clip = rounded(box.insetBy(dx: width * 0.1, dy: width * 0.1), radius * 0.8)
            context.saveGState()
            context.addPath(clip)
            context.clip()
            context.translateBy(x: 0, y: center.y * 2)
            context.scaleBy(x: 1, y: -1)
            context.draw(image, in: rect)
            context.restoreGState()
            svg += """
            <defs><clipPath id="logo"><path d="\(clip.svgPath)"/></clipPath></defs>
            <image x="\(rect.minX)" y="\(rect.minY)" width="\(rect.width)" height="\(rect.height)"
                   clip-path="url(#logo)" href="data:image/png;base64,\(png.base64EncodedString())"/>
            """
        }
    }

    func output() throws -> RenderedQR {
        let png = NSMutableData()
        guard let image = context.makeImage(),
              let destination = CGImageDestinationCreateWithData(png, UTType.png.identifier as CFString, 1, nil)
        else { throw QRRenderer.Failure.render }
        CGImageDestinationAddImage(destination, image, nil)
        guard CGImageDestinationFinalize(destination) else { throw QRRenderer.Failure.render }
        return RenderedQR(png: png as Data, svg: Data((svg + "</svg>").utf8))
    }
}
