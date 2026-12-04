// swift-tools-version:6.0
import PackageDescription

let package = Package(
    name: "WebRTC",
    platforms: [
        .iOS(.v10),
        .macOS(.v10_11),
        .visionOS(.v2),
    ],
    products: [
        .library(
            name: "WebRTC",
            targets: ["WebRTC"]),
    ],
    dependencies: [ ],
    targets: [
        .binaryTarget(
            name: "WebRTC",
            url: "https://github.com/Leask/WebRTC/releases/download/158.0.0/WebRTC-M158.xcframework.zip",
            checksum: "066b8f103fd6030ac224c66ef62f6f5a8405612d0a3c4f27ac582d57ecf7dea7"
        ),
    ]
)
