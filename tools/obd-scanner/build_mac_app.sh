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
.venv/bin/pip install --quiet --upgrade pip obd pyinstaller
.venv/bin/pyinstaller --noconfirm --windowed --name "OBD Scanner" obd_scanner.py
echo
echo "Done: $(pwd)/dist/OBD Scanner.app  (drag it into Applications)"
