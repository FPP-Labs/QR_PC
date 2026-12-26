// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "QRPC",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "QRPC", targets: ["QRPC"])
    ],
    targets: [
        .executableTarget(
            name: "QRPC",
            path: "Sources/QRPC"
        ),
        .testTarget(
            name: "QRPCTests",
            dependencies: ["QRPC"],
            path: "Tests/QRPCTests"
        )
    ]
)
