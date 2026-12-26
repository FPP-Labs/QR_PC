import Foundation
import Testing
@testable import QRPC

@Test func unicodeRoundTrip() throws {
    let payload = "Hello, Привет, こんにちは! 🍎"
    let output = try QRRenderer.render(text: payload, level: .M, style: QrStyle())
    let image = try QRScanner.image(data: output.png)
    #expect(image.width == 1024 && image.height == 1024)
    let hit = try #require(QRScanner.decode(cgImage: image).first)
    #expect(hit.text == payload)
    // Vision can read mirrored QR codes too. Verify the actual finder orientation.
    #expect(hit.outline[0].y < hit.outline[3].y)
    #expect(hit.outline[0].x < hit.outline[1].x)
}

@Test func styledVectorAndPNG() throws {
    var style = QrStyle(moduleStyle: .fluid, eyeStyle: .leaf, frameStyle: .badge,
                        frameText: "<Cafe> & Wi-Fi", logoWifi: true)
    style.applyTheme(.find("ocean_teal"))
    let output = try QRRenderer.render(text: qrPreviewURL, level: .L, style: style)
    let svg = String(decoding: output.svg, as: UTF8.self)
    #expect(XMLParser(data: output.svg).parse())
    #expect(svg.contains("&lt;Cafe&gt; &amp; Wi-Fi"))
    #expect(svg.contains("url(#fg)") && !svg.contains("<image"))
    #expect(try QRScanner.decode(data: output.png).first?.text == qrPreviewURL)
}

@Test func customLogo() throws {
    let logo = try QRRenderer.render(text: "icon", level: .M, style: QrStyle(), size: 64)
    let style = QrStyle(logoPNG: logo.png, logoShape: .circle)
    let output = try QRRenderer.render(text: qrPreviewURL, level: .L, style: style)
    #expect(String(decoding: output.svg, as: UTF8.self).contains("data:image/png;base64,\(logo.png.base64EncodedString())"))
    #expect(try QRScanner.decode(data: output.png).first?.text == qrPreviewURL)
}

@Test func inputLimits() {
    #expect(throws: QRRenderer.Failure.empty) {
        try QRRenderer.render(text: "", level: .M, style: QrStyle())
    }
    #expect(throws: QRRenderer.Failure.tooLong) {
        try QRRenderer.render(text: String(repeating: "é", count: 1451), level: .L, style: QrStyle())
    }
    #expect(throws: QRRenderer.Failure.capacity) {
        try QRRenderer.render(text: String(repeating: "x", count: 1800), level: .L, style: QrStyle(logoWifi: true))
    }
}

@Test func svgColorValidation() {
    #expect(throws: QRRenderer.Failure.render) {
        try QRRenderer.render(text: "test", level: .M, style: QrStyle(eyeColor: "#abc\"/>"))
    }
}
