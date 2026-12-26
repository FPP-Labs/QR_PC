import SwiftUI
import UniformTypeIdentifiers

struct RenderRequest: Equatable, Sendable {
    let text: String
    let level: ErrorCorrectionLevel
    let style: QrStyle

    static func == (lhs: Self, rhs: Self) -> Bool {
        // Canonically equivalent strings may encode different Wi-Fi passwords.
        lhs.text.utf8.elementsEqual(rhs.text.utf8) && lhs.level == rhs.level && lhs.style == rhs.style
    }

    func render(size: Int = 1024) async throws -> RenderedQR {
        try Task.checkCancellation()
        return try QRRenderer.render(text: text, level: level, style: style, size: size)
    }
}

enum ExportFormat: String, CaseIterable {
    case png = "PNG"
    case svg = "SVG"

    var type: UTType { self == .png ? .png : .svg }

    func write(_ result: RenderedQR, to url: URL) throws {
        try (self == .png ? result.png : result.svg).write(to: url, options: .atomic)
    }
}

@MainActor @Observable
final class CreateController {
    enum FaviconStatus {
        case loading
        case loaded(Data)
        case unavailable
    }
    var preset = CreatePreset.text
    var text = ""
    var ssid = ""
    var password = ""
    var security = WifiSecurity.wpa
    var hidden = false
    var correction = ErrorCorrectionLevel.M
    var style = QrStyle()
    var themeID = "classic" {
        didSet {
            if themeID != "custom" { style.applyTheme(.find(themeID)) }
        }
    }
    var logo = LogoMode.none
    var format = ExportFormat.png
    private(set) var customLogo: Data?
    private var favicon: (domain: String, status: FaviconStatus)?
    private var rendered: (request: RenderRequest, result: RenderedQR)?
    private(set) var error: String?
    private(set) var message: String?
    private(set) var testing = false

    var domain: String? {
        guard preset == .text, logo == .favicon else { return nil }
        return FaviconFetcher.extractDomain(from: text)
    }

    var faviconStatus: FaviconStatus? {
        guard let domain else { return nil }
        return favicon?.domain == domain ? favicon?.status : .loading
    }

    var request: RenderRequest {
        let payload = preset == .text ? text.trimmingCharacters(in: .whitespacesAndNewlines)
            : buildWifiPayload(ssid: ssid, password: password, security: security, hidden: hidden)
        var current = style
        switch logo {
        case .wifi: current.logoWifi = true
        case .custom: current.logoPNG = customLogo
        case .favicon:
            if case .loaded(let data) = faviconStatus { current.logoPNG = data }
        case .none: break
        }
        return RenderRequest(text: payload, level: current.hasLogo ? .H : correction, style: current)
    }

    // Never save or copy the previous preview while a new render is pending.
    var result: RenderedQR? {
        rendered?.request == request ? rendered?.result : nil
    }

    func update(_ input: RenderRequest) async {
        message = nil
        error = nil
        guard !input.text.isEmpty else { rendered = nil; return }
        guard input.text.utf8.count <= qrMaxBytes else {
            rendered = nil
            error = "Content exceeds \(qrMaxBytes) UTF-8 bytes."
            return
        }
        guard rendered?.request != input else { return }
        do {
            try await Task.sleep(for: .milliseconds(150))
            let output = try await input.render()
            guard !Task.isCancelled, request == input else { return }
            rendered = (input, output)
        } catch {
            if !Task.isCancelled, request == input { self.error = error.localizedDescription }
        }
    }

    func chooseLogo() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        panel.canChooseDirectories = false
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard let image = NSImage(contentsOf: url),
              let data = FaviconFetcher.encodeLogoPNG(from: image) else {
            message = "Could not read the selected image."
            return
        }
        customLogo = data
    }

    func fetchIcon(for domain: String?, fetch: @Sendable (String) async -> Data? = {
        await FaviconFetcher.shared.fetch(domain: $0)
    }) async {
        guard let domain, self.domain == domain, !Task.isCancelled else { return }
        if case .loaded = faviconStatus { return }
        favicon = (domain, .loading)
        do {
            try await Task.sleep(for: .milliseconds(400))
        } catch { return }
        guard self.domain == domain, !Task.isCancelled else { return }
        let data = await fetch(domain)
        guard self.domain == domain, !Task.isCancelled else { return }
        favicon = (domain, data.map(FaviconStatus.loaded) ?? .unavailable)
    }

    func copyImage() {
        guard let result else { return }
        let board = NSPasteboard.general
        board.clearContents()
        message = board.setData(result.png, forType: .png) ? "Image copied" : "Could not copy image."
    }

    func save() {
        guard let result else { return }
        let panel = NSSavePanel()
        panel.allowedContentTypes = [format.type]
        panel.nameFieldStringValue = "QR Code.\(format.rawValue.lowercased())"
        panel.canCreateDirectories = true
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let selected = format
        Task {
            do {
                try await Task.detached { try selected.write(result, to: url) }.value
                message = "Saved \(url.lastPathComponent)"
            } catch { message = error.localizedDescription }
        }
    }

    func testScan() async {
        guard !testing, let result else { return }
        let input = request
        testing = true
        defer { testing = false }
        do {
            let hits = try await Task.detached { try QRScanner.decode(data: result.png) }.value
            guard request == input else { return }
            message = hits.contains { $0.text.utf8.elementsEqual(input.text.utf8) }
                ? "Verified · Scanned content matches"
                : "Could not verify. Try a simpler style or stronger contrast."
        } catch {
            if request == input { message = error.localizedDescription }
        }
    }
}
