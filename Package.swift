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
            url: "https://github.com/Leask/WebRTC/releases/download/159.0.0/WebRTC-M159.xcframework.zip",
            checksum: "204307e45a19f7729ad582fa8e720f7caa8cd22dec2d8c67d25e9311a923490b"
        ),
    ]
)
