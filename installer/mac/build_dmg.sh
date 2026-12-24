#!/usr/bin/env bash
# Makes dist/JARVIS.dmg: a window with one icon in it, "Install JARVIS", and what to press if the Mac refuses to open it
# (dmg.png, drawn by dmg_picture.py). For a Mac only: hdiutil exists nowhere else. The release workflow runs it on a
# macOS runner, after build_helper.sh.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
[ "$(uname -s)" = Darwin ] || { echo "build_dmg.sh needs macOS (hdiutil)." >&2; exit 1; }

work="$(mktemp -d)"
volume=""
trap '[ -z "$volume" ] || hdiutil detach -force "$volume" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT
stage="$work/JARVIS"
python3 "$here/build.py" --stage "$stage"
rm -f "$stage/Read me first.txt"                      # (the picture says it)
mkdir -p "$stage/.background" "$repo/dist"
tiffutil -cathidpicheck "$here/dmg.png" "$here/dmg@2x.png" -out "$stage/.background/window.tiff"

# A disk image that can be written to is opened, Finder is asked to arrange its window, and it is packed for good.
size=$(($(du -sm "$stage" | cut -f1) + 60))
hdiutil create -quiet -volname "JARVIS" -srcfolder "$stage" -fs HFS+ -format UDRW -size "${size}m" "$work/open.dmg"
volume="$(hdiutil attach -readwrite -noverify -noautoopen "$work/open.dmg" | sed -n 's|.*\(/Volumes/.*\)|\1|p' | head -n 1)"
[ -d "$volume" ] || { echo "The disk image could not be opened." >&2; exit 1; }
arranged=0
for try in 1 2 3; do
  if osascript - "$(basename "$volume")" <<'ARRANGE'; then arranged=1; break; fi
on run argv
  with timeout of 60 seconds
    tell application "Finder"
      tell disk (item 1 of argv)
        open
        set current view of container window to icon view
        set toolbar visible of container window to false
        set statusbar visible of container window to false
        set the bounds of container window to {300, 160, 940, 648}
        set options to the icon view options of container window
        set arrangement of options to not arranged
        set icon size of options to 128
        set text size of options to 13
        set background picture of options to file ".background:window.tiff"
        set position of item "Install JARVIS.app" of container window to {320, 146}
        set extension hidden of item "Install JARVIS.app" to true
        update without registering applications
        delay 2
        close
      end tell
    end tell
  end timeout
end run
ARRANGE
  echo "Finder did not arrange the window (try $try)."; sleep 5
done
[ "$arranged" = 1 ] || { echo "The disk image's window could not be arranged." >&2; exit 1; }
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$volume/.DS_Store" ] && break; sleep 1; done
test -s "$volume/.DS_Store"
sync
for _ in 1 2 3 4 5; do if hdiutil detach -quiet "$volume"; then volume=""; break; fi; sleep 3; done
[ -z "$volume" ] || { hdiutil detach -force "$volume"; volume=""; }
rm -f "$repo/dist/JARVIS.dmg"
hdiutil convert -quiet "$work/open.dmg" -format UDZO -o "$repo/dist/JARVIS.dmg"
( cd "$repo/installer" && python3 -c 'import payload, pathlib, sys; payload.fits(pathlib.Path(sys.argv[1]))' "$repo/dist/JARVIS.dmg" )
echo "Made $repo/dist/JARVIS.dmg"
