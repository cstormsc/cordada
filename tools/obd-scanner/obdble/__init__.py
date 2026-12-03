"""Bluetooth LE support for ELM327 adapters.

Registers a pyserial URL handler so python-OBD can open "ble://<address>"
exactly like a serial port. On macOS the address is a UUID that the system
assigns to the device; get it from scan().
"""

import asyncio

import serial

if "obdble" not in serial.protocol_handler_packages:
    serial.protocol_handler_packages.append("obdble")

# Names that cheap and branded ELM327 BLE adapters advertise
OBD_HINTS = ("obd", "elm", "vlink", "v-link", "vgate", "icar", "konnwei", "kw9",
             "obdlink", "veepeak", "carly", "ancel", "topdon", "launch", "ios-", "android-")


def scan(timeout=6.0):
    """Returns [(name, address, likely_obd)] of nearby BLE devices, likely ones first."""
    from bleak import BleakScanner

    devices = asyncio.run(BleakScanner.discover(timeout=timeout))
    found = []
    for d in devices:
        name = d.name or ""
        if not name:
            continue
        likely = any(h in name.lower() for h in OBD_HINTS)
        found.append((not likely, name, d.address))
    # (name, address, looks like an OBD adapter), likely adapters first
    return [(name, addr, not unlikely) for unlikely, name, addr in sorted(found)]
