// swift-tools-version:6.0
import PackageDescription

let package = Package(
    name: "WebRTC",
    platforms: [
        .iOS(.v12),
        .macOS(.v13),
        .macCatalyst(.v14),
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
            url: "https://github.com/Leask/WebRTC/releases/download/159.0.0/WebRTC-M159.xcframework.zip",
            checksum: "6ee6a3cfc3057d9a716b46d9696db7a0a1e42b2e36a66d3cf961238800ddb91a"
        ),
    ]
)
