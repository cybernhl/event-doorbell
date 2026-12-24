#!/usr/bin/env bash
# Runs inside the android-emulator-runner step, emulator already booted.
set -uo pipefail
mkdir -p emu-results
LOG=emu-results/result.txt
exec > >(tee -a "$LOG") 2>&1

echo "=== emu-test start $(date -u +%FT%TZ) ==="
adb devices
for p in ro.build.version.release ro.build.version.sdk ro.product.cpu.abi ro.product.model sys.boot_completed; do
  echo "$p=$(adb shell getprop "$p" | tr -d '\r')"
done
adb shell wm size
adb shell wm density

APK=$(find emu-app/app/build/outputs/apk -name '*.apk' | head -1)
echo "APK=$APK"
ls -l "$APK"

T0=$(date +%s)
adb install -r "$APK"
echo "install_seconds=$(( $(date +%s) - T0 ))"

adb shell am start -n com.example.emutap/.MainActivity
sleep 3
adb shell dumpsys window windows | grep -E 'mCurrentFocus|mFocusedApp' || true

adb exec-out screencap -p > emu-results/emu-tap-before.png
ls -l emu-results/emu-tap-before.png

adb shell uiautomator dump /sdcard/ui-before.xml >/dev/null
adb pull /sdcard/ui-before.xml emu-results/ui-before.xml >/dev/null
grep -o 'text="Count: [0-9]*"' emu-results/ui-before.xml || true

# Find TAP ME button center from the UI hierarchy.
read -r TAP_X TAP_Y <<EOF
$(python3 - <<'PY'
import re
xml = open('emu-results/ui-before.xml').read()
m = re.search(r'text="TAP ME"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
if not m:
    m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"[^>]*text="TAP ME"', xml)
x1, y1, x2, y2 = map(int, m.groups())
print((x1 + x2) // 2, (y1 + y2) // 2)
PY
)
EOF
echo "tap_target=$TAP_X,$TAP_Y"

T0=$(date +%s)
for i in 1 2 3; do
  adb shell input tap "$TAP_X" "$TAP_Y"
  echo "tap $i done"
  sleep 1
done
echo "tap_seconds=$(( $(date +%s) - T0 ))"
sleep 1

adb exec-out screencap -p > emu-results/emu-tap-after.png
ls -l emu-results/emu-tap-after.png

adb shell uiautomator dump /sdcard/ui-after.xml >/dev/null
adb pull /sdcard/ui-after.xml emu-results/ui-after.xml >/dev/null
grep -o 'text="Count: [0-9]*"' emu-results/ui-after.xml || true

if grep -q 'text="Count: 3"' emu-results/ui-after.xml; then
  echo "RESULT=PASS counter reached 3 after 3 taps"
else
  echo "RESULT=FAIL counter did not reach 3"
  exit 1
fi
echo "=== emu-test end $(date -u +%FT%TZ) ==="
