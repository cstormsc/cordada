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
.venv/bin/pyinstaller --noconfirm --clean --windowed --name "OBD Scanner" \
  --osx-bundle-identifier local.obdscanner \
  --hidden-import obdble.protocol_ble --hidden-import economy --collect-submodules bleak \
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
