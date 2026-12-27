Pod::Spec.new do |spec|

  spec.name         = "WebRTC-lib"
  spec.version      = "159.0.0"
  spec.summary      = "WebRTC binaries for iOS, macOS, Mac Catalyst, and visionOS."
  spec.description  = <<-DESC
  An XCFramework built from the official WebRTC source, with Apple build
  configuration and framework packaging adjustments for these platforms.
  DESC

  spec.homepage     = "https://github.com/Leask/WebRTC"
  spec.license      = { :type => 'BSD', :file => 'WebRTC.xcframework/LICENSE' }
  spec.author       = "Stasel"
  spec.ios.deployment_target = '12.0'
  spec.osx.deployment_target = '13.0'
  spec.visionos.deployment_target = '2.0'

  spec.source       = { :http => "https://github.com/Leask/WebRTC/releases/download/159.0.0/WebRTC-M159.xcframework.zip" }
  spec.vendored_frameworks = "WebRTC.xcframework"

end
