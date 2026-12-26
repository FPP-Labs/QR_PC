import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import QRPC

@MainActor
@Test func exportAndRescan() async throws {
    let model = CreateController()
    model.text = "https://example.com/qr"
    await model.update(model.request)
    let output = try #require(model.result)
    await model.testScan()
    #expect(model.message?.contains("Verified") == true)

    let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: folder) }
    let png = folder.appendingPathComponent("example.png")
    let svg = folder.appendingPathComponent("example.svg")
    try ExportFormat.png.write(output, to: png)
    try ExportFormat.svg.write(output, to: svg)
    #expect(try Data(contentsOf: svg) == output.svg)
    let scan = ScanController()
    scan.open(png)
    for _ in 0..<200 where scan.busy { try await Task.sleep(for: .milliseconds(25)) }
    #expect(scan.selected?.text == model.text)
    scan.clear()
    #expect(scan.image == nil)
    #expect(scan.results.isEmpty)

    model.preset = .wifi
    model.ssid = " Test;Guest "
    model.password = "pass:word"
    model.logo = .wifi
    #expect(model.result == nil)
    #expect(model.request.level == .H)
    await model.update(model.request)
    let wifi = try #require(model.result)
    let info = try #require(try QRScanner.decode(data: wifi.png).first?.wifiInfo)
    #expect(info.ssid == model.ssid)
    #expect(info.password == model.password)

    model.preset = .text
    model.text = String(repeating: "é", count: 1500)
    await model.update(model.request)
    #expect(model.result == nil)
    #expect(model.error != nil)
}

@MainActor
@Test func offscreenViews() async throws {
    _ = NSApplication.shared
    let model = CreateController()
    model.text = qrPreviewURL
    model.style.moduleStyle = .fluid
    model.style.frameStyle = .badge
    model.themeID = "ocean_teal"
    await model.update(model.request)
    try await checkView(CreateView(model: model).environment(\.colorScheme, .light), name: "create", payload: model.request.text)
    try await checkView(StyleGallery(gallery: .modules, model: model).frame(maxHeight: .infinity), name: "gallery", width: 610, height: 440)
    model.preset = .wifi
    model.ssid = "Guest"
    model.logo = .wifi
    await model.update(model.request)
    try await checkView(CreateView(model: model).environment(\.colorScheme, .dark), name: "wifi", width: 760, height: 480, payload: model.request.text)
    try await checkView(ScanView(controller: ScanController()), name: "scan")
}

// Draw only the app's own view tree into an in-memory bitmap. Never order the window on screen.
@MainActor
private func checkView(_ view: some View, name: String, width: CGFloat = 940, height: CGFloat = 610,
                       payload: String? = nil) async throws {
    let rect = NSRect(x: 0, y: 0, width: width, height: height)
    let window = NSWindow(contentRect: rect, styleMask: [.borderless], backing: .buffered, defer: false)
    let controller = NSHostingController(rootView: view.background(Color(nsColor: .windowBackgroundColor)))
    let host = controller.view
    window.contentView = host
    defer { window.contentView = nil }
    try await Task.sleep(for: .milliseconds(250))
    host.layoutSubtreeIfNeeded()
    #expect(!window.isVisible)
    let minimum = controller.sizeThatFits(in: .zero)
    #expect(minimum.width <= width, "\(name) minimum width \(minimum.width)")
    #expect(minimum.height <= height, "\(name) minimum height \(minimum.height)")
    #expect(host.bounds.size == rect.size, "\(name) size \(host.bounds.size) expected \(rect.size)")
    let rep = try #require(host.bitmapImageRepForCachingDisplay(in: rect))
    host.cacheDisplay(in: rect, to: rep)
    let png = try #require(rep.representation(using: .png, properties: [:]))
    #expect(png.count > 5000)
    if let payload {
        let hits = try QRScanner.decode(data: png)
        #expect(hits.contains { $0.text == payload })
    }
    if let folder = ProcessInfo.processInfo.environment["QRPC_PREVIEW_DIR"] {
        try png.write(to: URL(fileURLWithPath: folder).appendingPathComponent("\(name).png"))
    }
}

@MainActor
@Test func multiCodeDrop() async throws {
    let context = try #require(CGContext(data: nil, width: 900, height: 450, bitsPerComponent: 8,
        bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: 900, height: 450))
    let inputs = ["https://example.org", "WIFI:T:nopass;S:Cafe;;"]
    for (index, input) in inputs.enumerated() {
        let png = try QRRenderer.render(text: input, level: .M, style: QrStyle(), size: 400).png
        context.draw(try QRScanner.image(data: png), in: CGRect(x: 25 + index * 450, y: 25, width: 400, height: 400))
    }
    let bitmap = NSBitmapImageRep(cgImage: try #require(context.makeImage()))
    let data = try #require(bitmap.representation(using: .png, properties: [:]))
    let provider = NSItemProvider(item: data as NSData, typeIdentifier: UTType.png.identifier)
    let scan = ScanController()
    #expect(scan.receive([provider]))
    for _ in 0..<200 where scan.busy { try await Task.sleep(for: .milliseconds(25)) }
    try #require(scan.results.count == 2)
    #expect(Set(scan.results.map(\.text)) == Set(inputs))
    scan.index = 1
    #expect(scan.selected == scan.results[1])
    try await checkView(ScanView(controller: scan), name: "results", width: 760, height: 480)
    #expect(scan.receive([provider]))
    scan.clear()
    try await Task.sleep(for: .milliseconds(200))
    #expect(scan.image == nil && scan.results.isEmpty && !scan.busy)
}

@MainActor
@Test func distinctUTF8Payloads() {
    let model = CreateController()
    model.preset = .wifi
    model.ssid = "Guest"
    model.password = "é"
    let original = model.request
    model.password = "e\u{301}"
    #expect(model.request != original)
}

@MainActor
@Test func svgRoundTrip() throws {
    var style = QrStyle(moduleStyle: .rounded, eyeStyle: .leaf, frameStyle: .corners)
    style.applyTheme(.find("violet"))
    let output = try QRRenderer.render(text: qrPreviewURL, level: .M, style: style)
    let image = try #require(NSImage(data: output.svg))
    let raster = try #require(image.tiffRepresentation)
    #expect(try QRScanner.decode(data: raster).first?.text == qrPreviewURL)
}

@MainActor
@Test func automaticFaviconTracksCurrentHost() async {
    let model = CreateController()
    model.text = "https://example.org/private?token=secret"
    await model.fetchIcon(for: model.domain) { _ in
        Issue.record("Favicon lookup must be opt-in")
        return nil
    }
    model.logo = .favicon
    let icon = Data([1, 2, 3])
    await model.fetchIcon(for: model.domain) { host in
        #expect(host == "example.org")
        return icon
    }
    #expect(model.request.style.logoPNG == icon)
    model.text = "https://example.org/another"
    #expect(model.request.style.logoPNG == icon)

    model.text = "https://example.net/"
    #expect(model.request.style.logoPNG == nil)
    await model.fetchIcon(for: model.domain) { host in
        #expect(host == "example.net")
        return nil
    }
    guard case .unavailable = model.faviconStatus else {
        Issue.record("A failed lookup must show the unavailable status")
        return
    }
}
