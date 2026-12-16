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
            checksum: "b5aa45c1a45bf5ceb826de69ee8dfcc6b8f2ee6787f09289522d4b573a2e4b17"
        ),
    ]
)
