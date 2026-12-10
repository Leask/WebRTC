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
            checksum: "78ee5ddac0f10d865269bd4175b0bc1d892d19d0e44fea84dd120108d6f84368"
        ),
    ]
)
