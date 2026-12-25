#!/usr/bin/env bash
# Runs inside android-emulator-runner with the emulator booted.
set -euo pipefail
adb wait-for-device
adb shell getprop sys.boot_completed
adb install -r upstream/target/sample-app/inspector-demo-debug.apk
adb shell am start -n com.example.inspectordemo/.MainActivity
sleep 3
mkdir -p out
./uiinspector-harness/target/release/uiinspector-harness out com.example.inspectordemo
adb exec-out screencap -p > out/adb-screencap.png || true
ls -lh out
