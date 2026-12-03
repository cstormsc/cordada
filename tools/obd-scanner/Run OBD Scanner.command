#!/bin/bash
# Double-click to run without building an app.
cd "$(dirname "$0")"
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3 \
         /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c \
      'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Install Python from https://www.python.org/downloads/macos/ and try again."
  read -r -p "Press Return to close."; exit 1
fi
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c 'import obd, bleak' 2>/dev/null; then
  rm -rf .venv && "$PY" -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet --only-binary=:all: obd bleak
fi
exec .venv/bin/python obd_scanner.py
