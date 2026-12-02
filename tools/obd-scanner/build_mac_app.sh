#!/bin/bash
# Builds "OBD Scanner.app" into ./dist. Run on the Mac: ./build_mac_app.sh
set -euo pipefail
cd "$(dirname "$0")"
if ! python3 -c "import tkinter" 2>/dev/null; then
  echo "Your python3 has no Tk. Install Python from https://www.python.org/downloads/macos/"
  echo "(or with Homebrew: brew install python-tk) and run this again."
  exit 1
fi
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip obd bleak pyinstaller
.venv/bin/pyinstaller --noconfirm --windowed --name "OBD Scanner" \
  --osx-bundle-identifier local.obdscanner \
  --hidden-import obdble.protocol_ble --collect-submodules bleak \
  obd_scanner.py

# macOS only lets an app use Bluetooth if it says why
APP="dist/OBD Scanner.app"
/usr/libexec/PlistBuddy -c "Add :NSBluetoothAlwaysUsageDescription string \
OBD Scanner connects to your Bluetooth OBD-II adapter to read the car's engine data." \
  "$APP/Contents/Info.plist" 2>/dev/null || true
codesign --force --deep --sign - "$APP"   # re-sign after editing Info.plist

echo
echo "Done: $(pwd)/$APP  (drag it into Applications)"
