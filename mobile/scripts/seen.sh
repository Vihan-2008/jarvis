# For .github/workflows/phone.yml: seen <file> takes a picture of the simulator $DEVICE.
# The picture is taken once the app is really there: its opening picture is one flat colour, so a
# far smaller file, and the home screen with its photograph a far larger one.
seen() {
  for n in $(seq 1 40); do
    sleep 10; xcrun simctl io "$DEVICE" screenshot "$1" > /dev/null 2>&1
    SIZE=$(stat -f %z "$1"); echo "$1 after $((n * 10)) s: $SIZE"
    if [ "$SIZE" -gt 200000 ] && [ "$SIZE" -lt 1500000 ]; then sleep 15; xcrun simctl io "$DEVICE" screenshot "$1"; return 0; fi
  done
  echo "The app never showed its first screen."
  xcrun simctl spawn "$DEVICE" log show --last 5m --predicate 'process == "JARVIS"' --style compact 2>/dev/null | grep -iE "error|fault|exception" | head -40 || true
  return 1
}
