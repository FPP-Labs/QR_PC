import AppKit
import Foundation

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest) async -> URLRequest? { nil }
}

public actor FaviconFetcher {
    public static let shared = FaviconFetcher()

    private let maxEntries = 64
    private let maxDownloadBytes = 2 * 1024 * 1024
    private let userAgent = "QR-PC-macOS/1.0.3 (+https://github.com/FPP-Labs/QR_PC)"
    private var cache: [String: Data] = [:]
    private var order: [String] = []

    private static let localSuffixes = [
        ".local", ".localhost", ".internal", ".lan", ".home",
        ".home.arpa", ".localdomain", ".corp", ".intranet", ".arpa",
    ]

    public nonisolated static func isPublicHostname(_ host: String) -> Bool {
        let h = host.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "."))
        guard !h.isEmpty, h.contains("."), h.count <= 253 else { return false }
        if h == "localhost" || localSuffixes.contains(where: { h.hasSuffix($0) }) {
            return false
        }
        guard h == host.lowercased(),
              h.utf8.allSatisfy({ (97...122).contains($0) || (48...57).contains($0) || $0 == 45 || $0 == 46 }),
              let suffix = h.split(separator: ".").last, suffix.first?.isLetter == true else { return false }
        for label in h.split(separator: ".", omittingEmptySubsequences: false) {
            if label.isEmpty || label.count > 63 || label.hasPrefix("-") || label.hasSuffix("-") {
                return false
            }
        }
        return true
    }

    public nonisolated static func extractDomain(from text: String) -> String? {
        var candidate = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !candidate.isEmpty,
              candidate.rangeOfCharacter(from: .whitespacesAndNewlines) == nil else {
            return nil
        }
        if !candidate.contains("://") {
            let firstPart = candidate.split(separator: "/", maxSplits: 1).first.map(String.init) ?? ""
            if firstPart.contains(".") && !candidate.uppercased().hasPrefix("WIFI:") {
                candidate = "https://" + candidate
            } else {
                return nil
            }
        }
        guard let components = URLComponents(string: candidate),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              components.user == nil, components.password == nil,
              let rawHost = components.url?.host else {
            return nil
        }
        let host = rawHost.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "."))
        return isPublicHostname(host) ? host : nil
    }

    public nonisolated static func encodeLogoPNG(from image: NSImage, maxDim: CGFloat = 256) -> Data? {
        let size = image.size
        guard size.width >= 1, size.height >= 1 else { return nil }
        let scale = min(1.0, maxDim / max(size.width, size.height))
        let targetW = max(1, Int(round(size.width * scale)))
        let targetH = max(1, Int(round(size.height * scale)))

        guard let rep = NSBitmapImageRep(
            bitmapDataPlanes: nil,
            pixelsWide: targetW,
            pixelsHigh: targetH,
            bitsPerSample: 8,
            samplesPerPixel: 4,
            hasAlpha: true,
            isPlanar: false,
            colorSpaceName: .deviceRGB,
            bytesPerRow: 0,
            bitsPerPixel: 0
        ) else {
            return nil
        }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        image.draw(in: NSRect(x: 0, y: 0, width: targetW, height: targetH))
        NSGraphicsContext.restoreGraphicsState()
        return rep.representation(using: .png, properties: [:])
    }

    public func fetch(domain: String, force: Bool = false) async -> Data? {
        guard Self.isPublicHostname(domain) else { return nil }
        if force {
            cache.removeValue(forKey: domain)
            order.removeAll { $0 == domain }
        } else if let hit = cache[domain] {
            order.removeAll { $0 == domain }
            order.append(domain)
            return hit
        }

        let candidates = [
            "https://\(domain)/apple-touch-icon.png",
            "https://\(domain)/favicon.ico",
        ]

        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 4.0
        config.timeoutIntervalForResource = 5.0
        let session = URLSession(configuration: config, delegate: NoRedirects(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }

        for urlStr in candidates {
            guard !Task.isCancelled, let url = URL(string: urlStr) else { continue }
            var request = URLRequest(url: url)
            request.setValue(userAgent, forHTTPHeaderField: "User-Agent")
            guard let (bytes, response) = try? await session.bytes(for: request),
                  let http = response as? HTTPURLResponse,
                  http.statusCode == 200,
                  response.expectedContentLength <= maxDownloadBytes else { continue }
            var data = Data()
            do {
                for try await byte in bytes {
                    if data.count >= maxDownloadBytes {
                        bytes.task.cancel()
                        data.removeAll()
                        break
                    }
                    data.append(byte)
                }
            } catch { continue }
            guard !Task.isCancelled, data.count >= 32,
                  let image = NSImage(data: data),
                  image.size.width >= 16,
                  image.size.height >= 16,
                  let png = Self.encodeLogoPNG(from: image) else {
                continue
            }
            cache[domain] = png
            order.removeAll { $0 == domain }
            order.append(domain)
            while order.count > maxEntries {
                let oldest = order.removeFirst()
                cache.removeValue(forKey: oldest)
            }
            return png
        }
        return nil
    }
}
