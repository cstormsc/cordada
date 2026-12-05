#!/bin/bash
# Builds "OBD Scanner.app" into ./dist. Run on the Mac: ./build_mac_app.sh
set -euo pipefail
cd "$(dirname "$0")"
# Find a Python 3.10+ with Tk. Apple's built-in python3 (3.9) is too old:
# the Bluetooth packages have no ready-made build for it.
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3 \
         /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c \
      'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed (this Mac only has $(python3 --version 2>&1))."
  echo "Install it from https://www.python.org/downloads/macos/ , then run this again."
  exit 1
fi
echo "Using $PY ($("$PY" --version))"
rm -rf .venv build
"$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet --only-binary=:all: obd bleak pyinstaller
.venv/bin/pyinstaller --noconfirm --clean --windowed --name "OBD Scanner" \
  --osx-bundle-identifier local.obdscanner \
  --hidden-import obdble.protocol_ble --hidden-import economy --hidden-import serial.tools.list_ports --collect-submodules bleak \
  obd_scanner.py

# macOS only lets an app use Bluetooth if it says why; without this it kills the app
APP="dist/OBD Scanner.app"
PLIST="$APP/Contents/Info.plist"
plutil -remove NSBluetoothAlwaysUsageDescription "$PLIST" 2>/dev/null || true
plutil -insert NSBluetoothAlwaysUsageDescription -string \
  "OBD Scanner connects to your Bluetooth OBD-II adapter to read engine data." "$PLIST"
plutil -extract NSBluetoothAlwaysUsageDescription raw "$PLIST" >/dev/null \
  || { echo "Could not add the Bluetooth permission to $PLIST"; exit 1; }
codesign --force --deep --sign - "$APP"   # re-sign after editing Info.plist

echo
echo "Done: $(pwd)/$APP  (drag it into Applications)"
