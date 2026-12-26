import Testing
@testable import QRPC

@Test func wifiEscaping() throws {
    let name = #"Cafe;P:bogus,\"Test"#
    let password = #"a:b;c\d,é"#
    let text = buildWifiPayload(ssid: name, password: password, security: .wpa, hidden: true)
    #expect(text.hasSuffix(";H:true;;"))
    let info = try #require(ScanResult(text: text).wifiInfo)
    #expect(info.ssid == name)
    #expect(info.password == password)
    #expect(info.security == "WPA")
    let open = buildWifiPayload(ssid: "Cafe", password: password, security: .nopass, hidden: false)
    #expect(open == "WIFI:T:nopass;S:Cafe;;")
    #expect(buildWifiPayload(ssid: " ", password: "", security: .wep, hidden: false).isEmpty)
}

@Test func urlActions() {
    #expect(ScanResult(text: "https://example.org/path").host == "example.org")
    for value in ["file:///tmp/test", "javascript:alert(0)", "http://", "https://bad url"] {
        #expect(ScanResult(text: value).url == nil)
    }
}

@Test func faviconPrivacy() {
    #expect(FaviconFetcher.extractDomain(from: "https://GitHub.com/user?secret") == "github.com")
    #expect(FaviconFetcher.extractDomain(from: "example.com/path") == "example.com")
    for input in ["127.0.0.1", "127.1", "https://[::1]", "http://localhost", "nas.local",
                  "test.home.arpa", "bad..example.com", "WIFI:T:WPA;S:example.com;;",
                  "user@example.com", "https://user:pass@example.org", "file:///tmp/a"] {
        #expect(FaviconFetcher.extractDomain(from: input) == nil)
    }
}
