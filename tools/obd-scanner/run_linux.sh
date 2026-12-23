#!/bin/bash
# Runs OBD Scanner on Linux (Debian, Ubuntu, Raspberry Pi OS, Fedora...).
# First run installs what it needs into .venv next to this script.
set -e
cd "$(dirname "$0")"
if ! python3 -c "import tkinter, ensurepip" 2>/dev/null; then
  echo "Installing Tk and venv (needs your password)..."
  if command -v apt-get >/dev/null; then sudo apt-get install -y python3-tk python3-venv
  elif command -v dnf >/dev/null; then sudo dnf install -y python3-tkinter
  elif command -v pacman >/dev/null; then sudo pacman -S --noconfirm tk
  else echo "Please install Tk for Python 3 (python3-tk), then run this again."; exit 1; fi
fi
# Also repairs a first run that was interrupted halfway
if ! .venv/bin/python -c "import obd, bleak" 2>/dev/null; then
  rm -rf .venv
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q obd bleak
fi
# USB adapters (/dev/ttyUSB0) need the "dialout" group (uucp on Arch)
for g in dialout uucp; do
  if getent group $g >/dev/null && ! id -nG | grep -qw $g; then
    echo "Giving you access to USB adapters (needs your password; log out and back in after)."
    sudo usermod -aG $g "$USER"
  fi
done
exec .venv/bin/python obd_scanner.py
