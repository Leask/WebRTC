# WebRTC Binaries for iOS, macOS, and visionOS
[![Latest version](https://img.shields.io/github/v/release/Leask/WebRTC)](https://github.com/Leask/WebRTC/releases)
[![Release Date](https://img.shields.io/github/release-date/Leask/WebRTC)](https://github.com/Leask/WebRTC/releases)
[![GitHub Actions Workflow Status](https://img.shields.io/github/actions/workflow/status/Leask/WebRTC/webrtc-release.yml?branch=latest&label=Release%20job)](https://github.com/Leask/WebRTC/actions/workflows/webrtc-release.yml)
[![Total Downloads](https://img.shields.io/github/downloads/Leask/WebRTC/total)](https://github.com/Leask/WebRTC/releases)


This fork of [stasel/WebRTC](https://github.com/stasel/WebRTC) distributes WebRTC binaries for iOS, macOS, Mac Catalyst, and visionOS.

Since version M80, Google has [deprecated](https://groups.google.com/g/discuss-webrtc/c/Ozvbd0p7Q1Y/m/M4WN2cRKCwAJ?pli=1) their mobile binary libraries distributions (Was officially using the [GoogleWebRTC pod](https://cocoapods.org/pods/GoogleWebRTC)). To get the most up to date WebRTC library, you can compile it on your own, or you can use precompiled binaries from here or other sources.

## 📦 Releases
The binary releases correspond with official Chromium releases and branches as specified in the [Chromium dashboard](https://chromiumdash.appspot.com/branches).

## 💡 Things to know
* All binaries in this repository are compiled from the official WebRTC [source code](https://webrtc.googlesource.com/src/).
* The [build script](scripts/build.sh) adapts the Apple build configuration and packages headers, privacy manifests, and platform metadata.
* The build process is open source using GitHub actions.
* Dynamic framework (xcframework format) which contains multiple binaries for macOS, iOS, and visionOS.
* Added support for extra encodings: VP9, H264 and AV1.
* H.265 / HEVC: the SDP negotiation and RTP packetization layer is compiled but WebRTC ships no HEVC encoder or decoder for Apple platforms.
* dSYM files are included in case you need them. You can download them from the [releases page](https://github.com/Leask/WebRTC/releases). *(Available from version M152).*

## 📢 Requirements
* iOS 12+ on devices and Intel simulators, iOS 14+ on arm64 simulators
* macOS 13+
* Mac Catalyst 14+
* visionOS 2.0+

## 📀 Binaries included
| **Platform / arch** | arm64  | x86_64 |
|---------------------|--------|---------|
| **iOS (device)**    |   ✅   |   N/A   |
| **iOS (simulator)** |   ✅   |    ✅   |
| **macOS**           |   ✅   |    ✅   |
| **Mac Catalyst**  |   ✅   |    ✅   |
| **visionOS (device)**    |   ✅   |   N/A   |
| **visionOS (simulator)** |   ✅   |   N/A   |

*Looking for 32 bit binaries? Please use [Version M94](https://github.com/stasel/WebRTC/releases/tag/94.0.0) or lower*

## 🚚 Installation

### Swift package manager
Xcode has a built-in support for Swift package manager. You can easily add the package by selecting File > Swift Packages > Add Package Dependency. Read more in [Apple documentation](https://developer.apple.com/documentation/xcode/adding_package_dependencies_to_your_app).

Or, you can add the following dependency to your `Package.swift` file:
```swift
dependencies: [
    .package(url: "https://github.com/Leask/WebRTC.git", .upToNextMajor("159.0.0"))
]
```

Use the `latest` branch to get the most up to date binary:

```swift
dependencies: [
    .package(url: "https://github.com/Leask/WebRTC.git", branch: "latest")
]
```

WebRTC is a dynamic framework. Xcode app targets embed it automatically when
you link the package product. For a standalone macOS executable, SwiftPM
may place `WebRTC.framework` alongside the executable without adding that
directory to its runpath. If `dyld` cannot load the adjacent framework, use
`swift run -Xlinker -rpath -Xlinker @executable_path` and distribute the
framework alongside the executable.

### CocoaPods

To use this fork, reference its podspec in your Podfile.

```ruby
pod 'WebRTC-lib', :podspec => 'https://raw.githubusercontent.com/Leask/WebRTC/latest/WebRTC-lib.podspec'
```

Run `pod install`.

### Carthage

Add the following dependency to the `Cartfile` in your project:
```
binary "https://raw.githubusercontent.com/Leask/WebRTC/latest/WebRTC.json"
```
Then update the dependencies using the following command:
```
carthage update --use-xcframeworks
```
And finally, add the xcframework located in `./Carthage/Build/WebRTC.xcframework` to your target(s) embedded frameworks.

Read more about Carthage: https://github.com/Carthage/Carthage

### Manual
1. Download the framework from the [releases](https://github.com/Leask/WebRTC/releases) section.
2. Unzip the file.
3. Add the xcframework to your target(s) embedded frameworks.


## 👷 Usage
To import WebRTC to your code add the following import statement
```swift
import WebRTC
```

For example code, see the upstream WebRTC demo app at https://github.com/stasel/WebRTC-iOS


## 🛠 Compile your own WebRTC Frameworks
If you wish to compile your own WebRTC binary framework, please refer to the following official guide:
https://webrtc.googlesource.com/src/+/refs/heads/main/docs/native-code/ios/README.md

You can also take a look at the [build script](scripts/build.sh) for more details.

## 📃 Licenses
* Build scripts (this repository): `BSD 3-Clause License`
* WebRTC License: https://webrtc.org/support/license
