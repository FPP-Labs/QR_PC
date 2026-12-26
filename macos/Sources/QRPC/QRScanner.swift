import CoreGraphics
import Foundation
import ImageIO
import Vision

enum QRScannerError: LocalizedError {
    case invalidImage
    case decodeFailed(String)

    var errorDescription: String? {
        switch self {
        case .invalidImage:
            return "Could not open this image. Try another PNG, JPEG, or WebP file."
        case .decodeFailed(let message):
            return message
        }
    }
}

enum QRScanner {
    // Apply EXIF orientation once so the preview and Vision use exactly the same pixels.
    static func image(from source: CGImageSource?) throws -> CGImage {
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: 6000
        ]
        guard let source,
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
        else { throw QRScannerError.invalidImage }

        switch image.alphaInfo {
        case .none, .noneSkipFirst, .noneSkipLast:
            return image
        default:
            // Composite transparent exports on white to preserve dark modules.
            guard let context = CGContext(
                data: nil, width: image.width, height: image.height, bitsPerComponent: 8,
                bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
            ) else { throw QRScannerError.invalidImage }
            let bounds = CGRect(x: 0, y: 0, width: image.width, height: image.height)
            context.setFillColor(CGColor(gray: 1, alpha: 1))
            context.fill(bounds)
            context.draw(image, in: bounds)
            guard let opaque = context.makeImage() else { throw QRScannerError.invalidImage }
            return opaque
        }
    }

    static func image(data: Data) throws -> CGImage {
        try image(from: CGImageSourceCreateWithData(data as CFData, nil))
    }

    static func image(url: URL) throws -> CGImage {
        guard url.isFileURL else { throw QRScannerError.invalidImage }
        return try image(from: CGImageSourceCreateWithURL(url as CFURL, nil))
    }

    static func decode(cgImage: CGImage) throws -> [ScanResult] {
        let request = VNDetectBarcodesRequest()
        request.symbologies = [.qr, .microQR]
        let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
        do {
            try handler.perform([request])
        } catch {
            throw QRScannerError.decodeFailed("Could not decode image: \(error.localizedDescription)")
        }

        return (request.results ?? []).compactMap { observation in
            guard let payload = observation.payloadStringValue, !payload.isEmpty else { return nil }
            let points = [observation.topLeft, observation.topRight, observation.bottomRight, observation.bottomLeft]
            return ScanResult(text: payload, outline: points.map { CGPoint(x: $0.x, y: 1 - $0.y) })
        }
    }

    static func decode(data: Data) throws -> [ScanResult] {
        try decode(cgImage: image(data: data))
    }

    static func decode(url: URL) throws -> [ScanResult] {
        try decode(cgImage: image(url: url))
    }

    static func scan(_ image: CGImage) async throws -> [ScanResult] {
        try Task.checkCancellation()
        return try decode(cgImage: image)
    }

    static func captureScreenRegion() async throws -> CGImage? {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("qr-pc-\(UUID()).png")
        defer { try? FileManager.default.removeItem(at: file) }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        process.arguments = ["-i", "-s", "-x", file.path]
        try Task.checkCancellation()
        try process.run()
        await withTaskCancellationHandler {
            await Task.detached { process.waitUntilExit() }.value
        } onCancel: {
            if process.isRunning { process.terminate() }
        }
        try Task.checkCancellation()
        guard process.terminationStatus == 0,
              FileManager.default.fileExists(atPath: file.path) else { return nil }
        return try image(url: file)
    }
}
