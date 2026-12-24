Pod::Spec.new do |s|
  s.name           = 'JarvisLink'
  s.version        = '1.0.0'
  s.summary        = 'The encrypted link from the JARVIS app to its owner\'s computer'
  s.description    = s.summary
  s.license        = 'MIT'
  s.author         = 'JARVIS'
  s.homepage       = 'https://github.com/Vihan-2008/jarvis'
  s.platforms      = { :ios => '17.5' }
  s.swift_version  = '5.9'
  s.source         = { :git => '' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  # Fetched by scripts/get-iroh.mjs, which checks them against known fingerprints.
  s.vendored_frameworks = 'Iroh.xcframework'
  s.source_files   = '*.swift'
  s.frameworks     = 'SystemConfiguration', 'Network', 'Security'
  s.libraries      = 'resolv'                       # (iroh reads the phone's name servers)
  s.pod_target_xcconfig = { 'DEFINES_MODULE' => 'YES', 'SWIFT_COMPILATION_MODE' => 'wholemodule' }
end
