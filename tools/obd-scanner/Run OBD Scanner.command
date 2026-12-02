#!/bin/bash
# Double-click to run without building an app.
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install --quiet obd bleak; }
exec .venv/bin/python obd_scanner.py
