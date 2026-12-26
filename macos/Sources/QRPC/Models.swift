import Foundation
import SwiftUI
import AppKit

public let qrPreviewURL = "https://github.com/FPP-Labs"
public let qrMaxBytes = 2900

public enum AppTab: String, CaseIterable, Identifiable {
    case scan
    case create

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .scan: return "Scan"
        case .create: return "Create"
        }
    }

    public var systemImage: String {
        switch self {
        case .scan: return "qrcode.viewfinder"
        case .create: return "qrcode"
        }
    }
}

public enum ErrorCorrectionLevel: String, CaseIterable, Identifiable, Sendable {
    case L, M, Q, H

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .L: return "Low (7%)"
        case .M: return "Medium (15%)"
        case .Q: return "Quartile (25%)"
        case .H: return "High (30%)"
        }
    }
}

public enum ModuleStyle: String, CaseIterable, Identifiable, Sendable {
    case square
    case rounded
    case dots
    case fluid
    case horizontal
    case vertical
    case diamond
    case classy

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .square: return "Classic"
        case .rounded: return "Rounded"
        case .dots: return "Dots"
        case .fluid: return "Fluid"
        case .horizontal: return "Horizontal Bars"
        case .vertical: return "Vertical Bars"
        case .diamond: return "Diamonds"
        case .classy: return "Classy Leaf"
        }
    }
}

public enum EyeStyle: String, CaseIterable, Identifiable, Sendable {
    case square
    case rounded
    case circle
    case extraRounded = "extra_rounded"
    case leaf
    case frameDot = "frame_dot"

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .square: return "Square"
        case .rounded: return "Rounded"
        case .circle: return "Circle"
        case .extraRounded: return "Squircle"
        case .leaf: return "Leaf"
        case .frameDot: return "Square + Dot"
        }
    }
}

public enum FrameStyle: String, CaseIterable, Identifiable, Sendable {
    case none
    case simple
    case corners
    case bannerBottom = "banner_bottom"
    case bannerTop = "banner_top"
    case badge
    case polaroid

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .none: return "None"
        case .simple: return "Thin Border"
        case .corners: return "Viewfinder"
        case .bannerBottom: return "Bottom Label"
        case .bannerTop: return "Top Label"
        case .badge: return "Card Badge"
        case .polaroid: return "Polaroid"
        }
    }

    public var hasLabel: Bool {
        switch self {
        case .bannerBottom, .bannerTop, .badge, .polaroid: return true
        default: return false
        }
    }
}

public enum LogoShape: String, CaseIterable, Identifiable, Sendable {
    case rounded
    case circle

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .rounded: return "Rounded"
        case .circle: return "Circle"
        }
    }
}

public enum LogoMode: String, CaseIterable, Identifiable, Sendable {
    case none
    case favicon
    case custom
    case wifi

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .none: return "None"
        case .favicon: return "Website Favicon"
        case .custom: return "Custom Image"
        case .wifi: return "Wi-Fi Symbol"
        }
    }
}

public enum WifiSecurity: String, CaseIterable, Identifiable, Sendable {
    case wpa = "WPA"
    case wep = "WEP"
    case nopass = "nopass"

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .wpa: return "WPA / WPA2"
        case .wep: return "WEP"
        case .nopass: return "Open"
        }
    }
}

public enum CreatePreset: String, CaseIterable, Identifiable, Sendable {
    case text
    case wifi

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .text: return "Text / URL"
        case .wifi: return "Wi-Fi"
        }
    }
}

public struct ColorThemePreset: Identifiable, Sendable {
    public let id: String
    public let label: String
    public let fg1: String
    public let fg2: String
    public let eye: String
    public let bg: String

    public static let all: [ColorThemePreset] = [
        .init(id: "classic", label: "Classic Black", fg1: "#111111", fg2: "#111111", eye: "#111111", bg: "#ffffff"),
        .init(id: "blue", label: "System Blue", fg1: "#0a84ff", fg2: "#0055d4", eye: "#0060df", bg: "#ffffff"),
        .init(id: "ocean_teal", label: "Ocean Teal", fg1: "#26a269", fg2: "#1c71d8", eye: "#1a5fb4", bg: "#ffffff"),
        .init(id: "sunset", label: "Sunset", fg1: "#e66100", fg2: "#c01c28", eye: "#a51d2d", bg: "#ffffff"),
        .init(id: "violet", label: "Violet", fg1: "#9141ac", fg2: "#3584e4", eye: "#613583", bg: "#ffffff"),
        .init(id: "slate", label: "Slate", fg1: "#241f31", fg2: "#5e5c64", eye: "#241f31", bg: "#ffffff"),
        .init(id: "inverted", label: "Dark Card", fg1: "#f6f5f4", fg2: "#deddda", eye: "#62a0ea", bg: "#1e1e1e"),
        .init(id: "custom", label: "Custom", fg1: "#111111", fg2: "#111111", eye: "#0a84ff", bg: "#ffffff"),
    ]

    public static func find(_ id: String) -> ColorThemePreset {
        all.first { $0.id == id } ?? all[0]
    }
}

public struct QrStyle: Equatable, Hashable, Sendable {
    public var moduleStyle: ModuleStyle = .square
    public var eyeStyle: EyeStyle = .square
    public var frameStyle: FrameStyle = .none
    public var frameText: String = "SCAN ME"
    public var fgColor: String = "#111111"
    public var fgColor2: String = "#111111"
    public var eyeColor: String = "#111111"
    public var bgColor: String = "#ffffff"
    public var logoPNG: Data? = nil
    public var logoShape: LogoShape = .rounded
    public var logoWifi: Bool = false

    public init(
        moduleStyle: ModuleStyle = .square,
        eyeStyle: EyeStyle = .square,
        frameStyle: FrameStyle = .none,
        frameText: String = "SCAN ME",
        fgColor: String = "#111111",
        fgColor2: String = "#111111",
        eyeColor: String = "#111111",
        bgColor: String = "#ffffff",
        logoPNG: Data? = nil,
        logoShape: LogoShape = .rounded,
        logoWifi: Bool = false
    ) {
        self.moduleStyle = moduleStyle
        self.eyeStyle = eyeStyle
        self.frameStyle = frameStyle
        self.frameText = frameText
        self.fgColor = fgColor
        self.fgColor2 = fgColor2
        self.eyeColor = eyeColor
        self.bgColor = bgColor
        self.logoPNG = logoPNG
        self.logoShape = logoShape
        self.logoWifi = logoWifi
    }

    public var hasLogo: Bool {
        logoPNG?.isEmpty == false || logoWifi
    }

    public mutating func applyTheme(_ theme: ColorThemePreset) {
        fgColor = theme.fg1
        fgColor2 = theme.fg2
        eyeColor = theme.eye
        bgColor = theme.bg
    }
}

public struct RGBColor: Sendable, Equatable {
    public let r: Double
    public let g: Double
    public let b: Double

    public init(hex: String) {
        var c = hex.trimmingCharacters(in: .whitespacesAndNewlines)
        if c.hasPrefix("#") { c.removeFirst() }
        if c.count == 3 {
            c = c.map { "\($0)\($0)" }.joined()
        }
        guard c.count == 6, let value = UInt64(c, radix: 16) else {
            self.r = 0; self.g = 0; self.b = 0
            return
        }
        self.r = Double((value >> 16) & 0xFF) / 255.0
        self.g = Double((value >> 8) & 0xFF) / 255.0
        self.b = Double(value & 0xFF) / 255.0
    }

    public var cgColor: CGColor {
        CGColor(srgbRed: r, green: g, blue: b, alpha: 1.0)
    }

    public var swiftUIColor: Color {
        Color(.sRGB, red: r, green: g, blue: b, opacity: 1.0)
    }

    public static func contrastTextHex(for bgHex: String) -> String {
        let rgb = RGBColor(hex: bgHex)
        let lum = 0.2126 * rgb.r + 0.7152 * rgb.g + 0.0722 * rgb.b
        return lum > 0.58 ? "#1e1e1e" : "#ffffff"
    }
}

public extension Color {
    func toHexString() -> String {
        guard let nsColor = NSColor(self).usingColorSpace(.sRGB) else {
            return "#000000"
        }
        let r = Int(round(max(0, min(1, nsColor.redComponent)) * 255))
        let g = Int(round(max(0, min(1, nsColor.greenComponent)) * 255))
        let b = Int(round(max(0, min(1, nsColor.blueComponent)) * 255))
        return String(format: "#%02x%02x%02x", r, g, b)
    }
}

public struct ScanResult: Identifiable, Equatable, Sendable {
    public let id = UUID()
    public let text: String
    /// Normalized points in top-left origin coordinate space (0...1, 0...1).
    public let outline: [CGPoint]

    public init(text: String, outline: [CGPoint] = []) {
        self.text = text
        self.outline = outline
    }

    public var url: URL? {
        let candidate = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !candidate.isEmpty,
              candidate.rangeOfCharacter(from: .whitespacesAndNewlines) == nil,
              let components = URLComponents(string: candidate),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              let host = components.host, !host.isEmpty else {
            return nil
        }
        return URL(string: candidate)
    }

    public var host: String {
        url?.host ?? ""
    }

    public var wifiInfo: (ssid: String, password: String, security: String)? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.uppercased().hasPrefix("WIFI:") else { return nil }
        var fields = [String: String]()
        var field = ""
        var escaped = false
        // Split only at unescaped separators. An SSID may itself contain ";P:".
        for ch in trimmed.dropFirst(5) + ";" {
            if escaped {
                field.append(ch)
                escaped = false
            } else if ch == "\\" {
                escaped = true
            } else if ch == ";" {
                if let colon = field.firstIndex(of: ":") {
                    fields[String(field[..<colon])] = String(field[field.index(after: colon)...])
                }
                field = ""
            } else {
                field.append(ch)
            }
        }
        guard let ssid = fields["S"], !ssid.isEmpty else { return nil }
        return (ssid, fields["P"] ?? "", fields["T"] ?? "")
    }
}

public func escapeWifiField(_ value: String) -> String {
    var result = value
    for ch in ["\\", ";", ",", ":", "\""] {
        result = result.replacingOccurrences(of: ch, with: "\\\(ch)")
    }
    return result
}

public func buildWifiPayload(ssid: String, password: String, security: WifiSecurity, hidden: Bool) -> String {
    let cleanSSID = ssid.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !cleanSSID.isEmpty else { return "" }
    var parts = ["T:\(security.rawValue)", "S:\(escapeWifiField(ssid))"]
    if security != .nopass && !password.isEmpty {
        parts.append("P:\(escapeWifiField(password))")
    }
    if hidden {
        parts.append("H:true")
    }
    return "WIFI:" + parts.joined(separator: ";") + ";;"
}
