#!/usr/bin/env bash
# Builds JARVIS's small Mac programs for both kinds of Mac, each as one program:
#
#   jarvis-sound-level   measures the Mac's own sound                      (sound_level.swift)
#   jarvis-menu          the menu-bar icon and the shortcuts from any app  (menu_bar.swift)
#   jarvis-marks         the line, rings and notes shown on the screen     (marks.swift)
#   jarvis-launcher      the program inside JARVIS.app                     (launcher.swift)
#
#   bash installer/mac/build_helper.sh [OUT_FOLDER]        (default: dist, beside the app)
#
# Needs a Mac with Apple's command line tools. The release workflow runs it before the Mac packages are built, so the
# packages carry ready-built programs for people who do not have those tools.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
out="${1:-$here/../../dist}"
mkdir -p "$out"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

build() {   # build <program> <source>
  local arch
  for arch in arm64 x86_64; do
    xcrun swiftc -O -target "$arch-apple-macos12.3" -o "$work/$1-$arch" "$here/$2"
  done
  lipo -create "$work/$1-arm64" "$work/$1-x86_64" -output "$out/$1"
  codesign --force -s - "$out/$1"       # (signed by nobody in particular: Apple's own chips start nothing unsigned)
  chmod 755 "$out/$1"
  lipo -info "$out/$1"
}

build jarvis-sound-level sound_level.swift
build jarvis-menu menu_bar.swift
build jarvis-marks marks.swift
build jarvis-launcher launcher.swift

# "Install JARVIS": the app a person double-clicks in the download, and its window (install_window.swift). Given
# JARVIS's icon and the hologram, and signed like the programs above.
app="$out/Install JARVIS.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
for arch in arm64 x86_64; do
  xcrun swiftc -O -target "$arch-apple-macos11.0" -o "$work/window-$arch" "$here/install_window.swift"
done
lipo -create "$work/window-arm64" "$work/window-x86_64" -output "$app/Contents/MacOS/Install JARVIS"
chmod 755 "$app/Contents/MacOS/Install JARVIS"
cp "$here/../hologram.png" "$app/Contents/Resources/hologram.png"
version="$(head -n 1 "$here/../../VERSION" | tr -d '\r')"      # (a carriage return would end up in Info.plist)
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Install JARVIS</string>
  <key>CFBundleDisplayName</key><string>Install JARVIS</string>
  <key>CFBundleIdentifier</key><string>local.jarvis.installer</string>
  <key>CFBundleExecutable</key><string>Install JARVIS</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>${version}</string>
  <key>CFBundleVersion</key><string>${version}</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSDocumentsFolderUsageDescription</key><string>JARVIS keeps its memory as notes in your Documents folder.</string>
</dict>
</plist>
PLIST
if python3 -c 'import sys' 2>/dev/null; then
  iconset="$work/installer.iconset"; mkdir -p "$iconset"
  ( cd "$here/../.." && python3 -m jcc.icon "$iconset/icon_512x512@2x.png" 1024 ) || true
  for size in 16 32 128 256 512; do
    sips -z "$size" "$size" "$iconset/icon_512x512@2x.png" --out "$iconset/icon_${size}x${size}.png" >/dev/null 2>&1 || true
    [ "$size" = 512 ] || sips -z "$((size * 2))" "$((size * 2))" "$iconset/icon_512x512@2x.png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$iconset" -o "$app/Contents/Resources/AppIcon.icns" || echo "Install JARVIS has the plain icon."
fi
codesign --force --deep -s - "$app"
plutil -lint "$app/Contents/Info.plist"
echo "made $app"
