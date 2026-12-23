#!/usr/bin/env python3
"""OBD Scanner: read and clear trouble codes, watch live engine data, check
what could be causing a shake, and compare air-fuel ratio and performance with
stock values, through an ELM327 adapter (Bluetooth, Bluetooth LE or USB).

Needs: pip3 install obd bleak"""

import csv
import glob
import json
import math
import plistlib
import queue
import subprocess
import random
import sys
import threading
import time
import webbrowser
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import diagnosis
import economy
import performance

DEMO_PORT = "Demo (no car)"
LOG_DIR = Path.home() / "Documents" / "OBD Scanner"
SETTINGS = LOG_DIR / "settings.json"
HISTORY_LEN = 600   # about 10 minutes of readings
TEST_SECONDS = 30   # longest full-throttle recording

PROTOCOLS = {
    "Auto-detect": None,
    "CAN 11-bit 500k (SX4)": "6",
    "K-line KWP2000 (ISO 14230)": "5",
    "K-line ISO 9141-2": "3",
    "CAN 29-bit 500k": "7",
    "CAN 11-bit 250k": "8",
    "CAN 29-bit 250k": "9",
}

# What the app asks the car for (python-OBD names, plus WB_LAMBDA defined below)
POLL = ["RPM", "SPEED", "SHORT_FUEL_TRIM_1", "LONG_FUEL_TRIM_1", "COOLANT_TEMP", "MAF",
        "O2_B1S1", "O2_B1S2", "WB_LAMBDA", "COMMANDED_EQUIV_RATIO", "TIMING_ADVANCE",
        "ENGINE_LOAD", "INTAKE_TEMP", "THROTTLE_POS", "BAROMETRIC_PRESSURE",
        "CONTROL_MODULE_VOLTAGE", "FUEL_STATUS", "RUN_TIME", "FUEL_RATE"]
# Smaller set polled during the full-throttle test, for more readings per second
FAST_POLL = ["RPM", "MAF", "THROTTLE_POS", "TIMING_ADVANCE", "WB_LAMBDA",
             "COMMANDED_EQUIV_RATIO", "INTAKE_TEMP"]

# Rows in the live table: (key, label); AFR and AFR_TARGET are worked out from lambda
LIVE_ROWS = [
    ("RPM", "Engine speed"),
    ("AFR", "Air-fuel ratio (measured)"),
    ("AFR_TARGET", "Air-fuel ratio (target)"),
    ("SHORT_FUEL_TRIM_1", "Short-term fuel trim"),
    ("LONG_FUEL_TRIM_1", "Long-term fuel trim"),
    ("COOLANT_TEMP", "Coolant temperature"),
    ("MAF", "Mass air flow"),
    ("O2_B1S1", "O2 sensor (front)"),
    ("O2_B1S2", "O2 sensor (rear)"),
    ("TIMING_ADVANCE", "Timing advance"),
    ("ENGINE_LOAD", "Engine load"),
    ("THROTTLE_POS", "Throttle position"),
    ("INTAKE_TEMP", "Intake air temperature"),
    ("SPEED", "Vehicle speed"),
    ("CONTROL_MODULE_VOLTAGE", "Battery / charging voltage"),
    ("FUEL_STATUS", "Fuel system"),
    ("RUN_TIME", "Time since start"),
]
TRIMS = {"SHORT_FUEL_TRIM_1", "LONG_FUEL_TRIM_1"}
TRIM_LIMIT = 10.0  # percent; beyond this the row is highlighted
CYLINDERS = 4
PASTE_KEYS = "⌘V" if sys.platform == "darwin" else "Ctrl+V"

RED, AMBER, BLUE, GREEN, GREY = "#c0392b", "#b9770e", "#2471a3", "#1e8449", "#777777"
LEVEL_COLOUR = {diagnosis.PROBLEM: RED, diagnosis.CHECK: AMBER,
                diagnosis.INFO: BLUE, diagnosis.OK: GREEN}
STATUS_COLOUR = {diagnosis.SUSPECT: RED, diagnosis.UNLIKELY: GREEN,
                 diagnosis.RULED_OUT: GREEN, diagnosis.UNTESTED: GREY,
                 diagnosis.MANUAL: BLUE}
VERDICT = {performance.GOOD: ("Like stock", GREEN), performance.WARN: ("Check", AMBER),
           performance.BAD: ("Out of range", RED), performance.NONE: ("–", GREY)}


def bluetooth_allowed():
    """A built .app must declare Bluetooth use in Info.plist, or macOS kills it on first use."""
    if not getattr(sys, "frozen", False) or sys.platform != "darwin":
        return True
    plist = Path(sys.executable).resolve().parent.parent / "Info.plist"
    try:
        with open(plist, "rb") as f:
            return "NSBluetoothAlwaysUsageDescription" in plistlib.load(f)
    except Exception:
        return True  # can't tell; don't block


# Ports every Mac has that are never an OBD adapter
NOT_ADAPTERS = ("bluetooth-incoming", "debug-console", "wlan-debug", "bluetooth-modem")
OBD_NAME_HINTS = ("obd", "elm", "vlink", "v-link", "vgate", "icar", "konnwei", "spp",
                  "veepeak", "obdlink", "usbserial", "wchusbserial", "usbmodem",
                  "ttyusb", "ttyacm", "rfcomm")


def serial_ports():
    """Serial ports that could be an OBD adapter, likeliest first."""
    # macOS: /dev/cu.*; Linux: USB adapters are ttyUSB/ttyACM, paired Bluetooth is rfcomm
    found = glob.glob("/dev/cu.*") + [p for pat in ("ttyUSB*", "ttyACM*", "rfcomm*")
                                      for p in glob.glob("/dev/" + pat)]
    ports = [p for p in found if not any(n in p.lower() for n in NOT_ADAPTERS)]
    return sorted(ports, key=lambda p: (not any(h in p.lower() for h in OBD_NAME_HINTS), p))


def port_choices():
    """[(label, device path)] for the Adapter list, e.g. ("USB: ttyUSB0 (FT232R USB UART)",
    "/dev/ttyUSB0")."""
    desc = {}
    try:
        from serial.tools import list_ports
        for info in list_ports.comports():
            d = (info.product or info.description or "").strip()
            if d and d.lower() != "n/a":
                desc[info.device] = d
    except Exception:
        pass
    out = []
    for p in serial_ports():
        name = p.rsplit("/", 1)[-1].removeprefix("cu.")
        d = desc.get(p, "")
        extra = f" ({d})" if d and d.lower() not in name.lower() else ""
        out.append((f"{port_kind(p)}: {name}{extra}", p))
    return out


def short_fuel_status(value):
    s = value[0] if isinstance(value, tuple) else str(value)
    if s.startswith("Closed loop, using at least"):
        return "Closed loop (fault)"
    if s.startswith("Closed loop"):
        return "Closed loop"
    if "temperature" in s:
        return "Open loop (cold)"
    if "load" in s:
        return "Open loop (full load/decel)"
    if "failure" in s:
        return "Open loop (fault)"
    return s or "–"


def format_value(name, num, unit=""):
    if name == "RUN_TIME":
        return f"{int(num) // 60}:{int(num) % 60:02d}"
    if name == "RPM":
        return f"{num:.0f} rpm"
    if name.startswith("O2_") or name == "CONTROL_MODULE_VOLTAGE":
        return f"{num:.2f} V"
    if name in ("WB_LAMBDA", "COMMANDED_EQUIV_RATIO"):
        return f"λ {num:.3f}"
    return f"{num:.1f} {unit}".strip()


def display_rows(data):
    """data: {name: number or str}. Returns {row key: text} for the live table."""
    out = {}
    units = {"SHORT_FUEL_TRIM_1": "%", "LONG_FUEL_TRIM_1": "%", "COOLANT_TEMP": "°C",
             "MAF": "g/s", "TIMING_ADVANCE": "°", "ENGINE_LOAD": "%", "INTAKE_TEMP": "°C",
             "THROTTLE_POS": "%", "SPEED": "km/h"}
    for key, value in data.items():
        if key == "FUEL_STATUS":
            out[key] = short_fuel_status(value)
        elif isinstance(value, (int, float)):
            out[key] = format_value(key, value, units.get(key, ""))
    for src, dst in (("WB_LAMBDA", "AFR"), ("COMMANDED_EQUIV_RATIO", "AFR_TARGET")):
        lam = data.get(src)
        if isinstance(lam, (int, float)) and lam > 0:
            out[dst] = f"{performance.STOICH * lam:.1f} : 1  (λ {lam:.2f})"
    return out


DEBUG_LOG = LOG_DIR / "debug.log"


def start_debug_log():
    """Logs every command the adapter sends and receives, for troubleshooting."""
    import logging
    from logging.handlers import RotatingFileHandler

    import obd

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    for h in list(obd.logger.handlers):
        if getattr(h, "_obd_scanner", False):
            obd.logger.removeHandler(h)
            h.close()
        elif isinstance(h, logging.StreamHandler):
            h.setLevel(logging.WARNING)  # keep the console quiet
    handler = RotatingFileHandler(DEBUG_LOG, mode="w", maxBytes=2_000_000, backupCount=1)
    handler._obd_scanner = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    obd.logger.addHandler(handler)
    obd.logger.setLevel(logging.DEBUG)
    return obd.logger


# Every way the app tries to reach the engine computer when the usual ones fail:
# (ELM protocol, header to send or None, description). Many Suzukis sold outside
# the US use K-line and only answer when the engine computer (address 10) is
# addressed directly: header 81 10 F1.
SEARCH = [
    ("5", None, "K-line KWP2000, fast init"),
    ("5", "8110F1", "K-line KWP2000, fast init, addressed to the engine computer"),
    ("4", None, "K-line KWP2000, slow init"),
    ("4", "8110F1", "K-line KWP2000, slow init, addressed to the engine computer"),
    ("3", None, "K-line ISO 9141-2"),
    ("6", None, "CAN 11-bit 500k"),
    ("8", None, "CAN 11-bit 250k"),
    ("7", None, "CAN 29-bit 500k"),
    ("9", None, "CAN 29-bit 250k"),
    ("1", None, "J1850 PWM"),
    ("2", None, "J1850 VPW"),
]


def answered_0100(lines):
    """True if the adapter's reply lines contain a real answer to 0100."""
    text = "".join(lines).replace(" ", "").upper()
    return "4100" in text and "ERROR" not in text and "UNABLE" not in text


class Cancelled(Exception):
    """The user pressed Cancel while connecting."""


class ConnectionLost(RuntimeError):
    """The adapter went away (USB unplugged, Bluetooth dropped) after connecting."""


def port_kind(port):
    """'USB', 'Bluetooth' or 'Bluetooth LE', for messages."""
    p = port.lower()
    if p.startswith("ble://"):
        return "Bluetooth LE"
    if "usb" in p or "ttyacm" in p:
        return "USB"
    return "Bluetooth"


ENGINE_OFF_VOLTS = 12.8


def battery_note(volts):
    """What the battery voltage says about the engine. Cheap adapters read a few tenths
    low, so between 12.8 and 13.2 V it could be either and only the voltage is given."""
    if volts is None:
        return ""
    if volts >= 13.2:
        return f"battery {volts:.1f} V, engine running"
    if volts >= ENGINE_OFF_VOLTS:
        return f"battery {volts:.1f} V"
    if volts >= 11.8:
        return f"battery {volts:.1f} V, engine off"
    return f"battery {volts:.1f} V, low"


def protocol_label(proto, header=None):
    for p, h, label in SEARCH:
        if p == proto and h == header:
            return label
    return next((k for k, v in PROTOCOLS.items() if v == proto), f"protocol {proto}")


def check_serial_port(port):
    """Turns USB and serial-port problems into clear messages. python-OBD would only
    say 'no reply' for all of them."""
    import errno
    import os

    import serial

    if not os.path.exists(port):
        raise RuntimeError(f"{port} isn't there any more: the adapter was unplugged. Plug it "
                           "in, wait 2 seconds, press ↻ and pick it again.")
    try:
        s = serial.Serial(port, 38400, timeout=1, exclusive=True)
        s.close()
    except (OSError, serial.SerialException) as e:
        code = getattr(e, "errno", None)
        text = str(e).lower()
        if isinstance(e, PermissionError) or code == errno.EACCES or "permission" in text:
            if sys.platform.startswith("linux"):
                raise RuntimeError(
                    f"No permission to use {port}. Run ./run_linux.sh once (it adds you to "
                    "the 'dialout' group), then log out and back in.") from e
            raise RuntimeError(f"No permission to use {port}: {e}") from e
        if code in (errno.EBUSY, errno.EAGAIN) or "busy" in text or "lock" in text:
            raise RuntimeError(
                f"Another program is using {port} (another OBD app, a terminal, or an "
                "earlier copy of this app). Close it and try again.") from e
        raise RuntimeError(f"Couldn't open {port}: {e}") from e


class RealCar:
    def __init__(self, port, protocol, preferred=None, label=None, progress=None,
                 cancel=None):
        import obd

        self.obd = obd
        self.port, self.label = port, label or port
        self.kind = port_kind(port)
        self.ble = port.startswith("ble://")
        self._progress = progress or (lambda _msg: None)
        self._cancel = cancel or threading.Event()
        self.log = start_debug_log()
        self.log.info("OBD Scanner connecting to %s (%s), protocol %s", port, self.kind,
                      protocol or "auto")
        self.c = None
        self.cylinders = CYLINDERS  # the app sets the chosen car's count after connecting
        self.failures = 0
        self.link = None    # (protocol, header) that worked, to remember for next time
        self.volts = None
        self.adapter = ""   # adapter's own name and version, e.g. "ELM327 v1.5"
        try:
            self._connect(protocol, preferred)
        except BaseException:
            if self.c is not None:
                self.c.close()
            raise

    # ---- progress, cancelling, adapter traffic ----
    def _say(self, msg):
        self.log.info("Status: %s", msg)
        self._progress(msg)

    def _check(self):
        if self._cancel.is_set():
            self.log.info("Cancelled by the user")
            raise Cancelled()

    def _wait(self, seconds):
        if self._cancel.wait(seconds):
            self._check()

    def _open(self, proto, baud):
        self._check()
        self.c = self.obd.OBD(self.port, protocol=proto, baudrate=baud, fast=False, timeout=2)
        return self.c.status()

    def _raw(self, cmd, delay=None):
        """Sends one command straight to the adapter and returns its reply lines."""
        lines = self.c.interface._ELM327__send(cmd.encode(), delay=delay)
        self.log.info("Raw: %s -> %s", cmd, " | ".join(lines) or "(nothing)")
        return lines

    def _adapter_info(self):
        """Reads the adapter's name and the battery voltage (for messages)."""
        try:
            name = [x for x in self._raw("ATI") if x.strip() and x.strip() != "ATI"]
            self.adapter = name[0].strip() if name else ""
            r = self.c.query(self.obd.commands.ELM_VOLTAGE, force=True)
            v = r.value
            self.volts = float(v.magnitude if hasattr(v, "magnitude") else v) if v is not None \
                else None
        except Exception as e:
            self.log.info("Couldn't read adapter info: %s", e)
        bits = [b for b in (self.adapter, battery_note(self.volts)) if b]
        return f" ({', '.join(bits)})" if bits else ""

    def _no_adapter_error(self):
        if self.ble:
            import obdble.protocol_ble as ble
            return RuntimeError(f"Couldn't connect to the Bluetooth LE adapter: "
                                f"{ble.last_error or 'no reply'}.")
        if self.kind == "USB":
            return RuntimeError(
                f"The USB adapter at {self.port} doesn't reply. Unplug it from the car and "
                "the computer for 10 seconds, plug it back in, and try again. If it has a "
                "switch, set it to HS-CAN (the normal OBD position).")
        return RuntimeError(
            "No reply from the Bluetooth adapter. Check it isn't connected to another device "
            "(a phone app or another computer), unplug it for 10 seconds, and pick the "
            "adapter's own name in the list (not Bluetooth-Incoming-Port).")

    def _silent_car_hint(self):
        if self.volts is not None and self.volts < ENGINE_OFF_VOLTS:
            return (f" The battery reads {self.volts:.1f} V, so the engine seems to be off: "
                    "start it (or turn the ignition fully on) and try again.")
        return ""

    # ---- connecting ----
    def _connect(self, protocol, preferred):
        obd = self.obd
        if self.ble:
            import obdble  # noqa: F401  (registers the ble:// handler)
        else:
            self._say(f"Opening the {self.kind} adapter ({self.port.rsplit('/', 1)[-1]})…")
            check_serial_port(self.port)
        # BLE ignores baud rate; giving one skips python-OBD's slow baud-rate search
        baud = 38400 if self.ble else None
        opening = ("Connecting to the Bluetooth LE adapter (finding it can take 20 seconds)"
                   if self.ble else f"Waking the {self.kind} adapter")

        # The way that worked last time, if any: fastest when it still works
        if preferred and tuple(preferred) != (protocol, None):  # else it's tried below anyway
            proto, header = preferred[0], preferred[1]
            self._say(f"{opening}, then asking the car the way it answered last time "
                      f"({protocol_label(proto, header)})…")
            try:
                self._connect_with(baud, proto, header)
                return
            except Cancelled:
                raise
            except RuntimeError as e:
                self.log.info("Last time's protocol %s didn't work now: %s", preferred, e)
                self._wait(3)

        # A chosen protocol "connects" even when the car gives no real answer, so if
        # nothing can be read, try again with auto-detect before giving up.
        attempts = [protocol, None] if protocol else [None]
        for i, attempt in enumerate(attempts):
            what = protocol_label(attempt) if attempt else "auto-detect"
            if i:
                self._say(f"The car didn't answer on {protocol_label(attempts[0])}. "
                          "Letting the adapter detect the protocol itself…")
                self._wait(3)  # let the adapter finish resetting before reopening it
            else:
                self._say(f"{opening}, then asking the car ({what})…")
            # Cheap adapters can be slow to wake up: give the first contact 3 tries
            for wake in range(3 if i == 0 else 1):
                if wake:
                    self._say(f"The adapter didn't reply; trying again ({wake + 1} of 3)…")
                    self._wait(3)
                if self._open(attempt, baud) != obd.OBDStatus.NOT_CONNECTED:
                    break
                self.c.close()
                if self.ble:
                    break  # the BLE layer already scanned and retried
            if self.c.status() == obd.OBDStatus.NOT_CONNECTED:
                self.c.close()
                if i == 0:
                    raise self._no_adapter_error()
                continue
            info = self._adapter_info()
            if not self.c.is_connected():
                self.log.info("Protocol %s: car not connected", attempt or "auto")
                self._say(f"Adapter OK{info}. The car didn't answer on {what}…")
                self.c.close()
                continue
            self._say(f"Adapter OK{info}. Asking the car which readings it offers…")
            self._find_commands()
            if self.cmds:
                break
            self.log.info("Protocol %s: connected but no data from the car", attempt or "auto")
            self.c.close()
        else:
            self._wait(3)
            self._search_protocols(baud)
            return
        self.link = (self.c.interface.protocol_id(), None)
        self._connected_name()

    def _connected_name(self, extra=""):
        self.protocol = f"{self.c.protocol_name()}{extra}"
        self.name = (f"{self.label} · {self.protocol} · "
                     f"{len(self.cmds)} live readings")
        if self.volts is not None:
            self.name += f" · {battery_note(self.volts)}"
        short = self.c.protocol_name()
        short = short[short.find("(") + 1:short.rfind(")")] if "(" in short else short
        self.summary = f"Connected · {self.kind} · {short}"
        self.log.info("Connected: %s; reading %s", self.name, ", ".join(self.cmds))

    def _search_protocols(self, baud):
        """Tries every protocol and addressing until the engine computer answers."""
        obd = self.obd
        self.log.info("Searching every protocol for the engine computer")
        if self._open("6", baud) == obd.OBDStatus.NOT_CONNECTED:
            raise RuntimeError("The adapter stopped answering.")
        found = None
        total = len(SEARCH)
        try:
            for n, (proto, header, label) in enumerate(SEARCH, 1):
                self._check()
                left = sum(7 if p in "345" else 3 for p, _, _ in SEARCH[n - 1:])
                self._say(f"The car didn't answer the usual way, so trying every protocol "
                          f"({n} of {total}): {label}… about {left} s left")
                for cmd in ("ATD", "ATE0", "ATH1", "ATL0", "ATSP" + proto):
                    self._raw(cmd)
                if header:
                    self._raw("ATSH" + header)
                # K-line needs a few seconds to wake the engine computer up
                lines = self._raw("0100", delay=6 if proto in "345" else 1.5)
                self._check_link()  # unplugged is not the same as a silent car
                if answered_0100(lines):
                    self.log.info("The engine computer answers on: %s", label)
                    found = (proto, header)
                    break
        finally:
            self.c.close()
        if not found:
            raise RuntimeError(
                "The adapter works, but the engine computer didn't answer on any protocol "
                "(CAN, K-line or J1850)." + (
                " If the adapter has an HS/MS switch, set it to HS (HS-CAN) and try again."
                if self.kind == "USB" else "") + (self._silent_car_hint() or
                " Likely causes: the adapter can't talk to cars properly (common in cheap "
                "clones), or the OBD port's fuse is blown."))
        self._say(f"Found it: the engine computer answers on {protocol_label(*found)}. "
                  "Connecting…")
        self._wait(3)
        self._connect_with(baud, *found)

    def _connect_with(self, baud, proto, header=None):
        obd = self.obd
        if self._open(proto, baud) == obd.OBDStatus.NOT_CONNECTED:
            self.c.close()
            raise self._no_adapter_error()
        info = self._adapter_info()
        if header:
            self._raw("ATSH" + header)
            self._raw("0100", delay=6)  # wake the engine computer with the right address
        self._say(f"Adapter OK{info}. Checking which readings the car offers…")
        self._find_commands()
        if not self.cmds:
            self.c.close()
            raise RuntimeError(f"The car didn't answer on {protocol_label(proto, header)}.")
        self.link = (proto, header)
        self._connected_name(" (addressed to the engine computer)" if header else "")

    def _check_link(self):
        """Raises ConnectionLost if the adapter has gone away."""
        if self.c.status() != self.obd.OBDStatus.NOT_CONNECTED:
            return
        if self.kind == "USB":
            raise ConnectionLost("Lost the USB adapter: the cable came out or the adapter "
                                 "lost power. Plug it back in and press Connect.")
        raise ConnectionLost(f"The {self.kind} connection dropped (out of range, or the "
                             "adapter lost power). Press Connect to reconnect.")

    def _find_commands(self):
        from obd import OBDCommand
        from obd.protocols import ECU

        obd = self.obd
        self.cmds = {}
        for name in POLL:
            if name != "WB_LAMBDA" and self.c.supports(obd.commands[name]):
                self.cmds[name] = obd.commands[name]
        wb = [p for p in ("O2_S1_WR_CURRENT", "O2_S1_WR_VOLTAGE")
              if self.c.supports(obd.commands[p])]
        if not self.cmds:
            # The car didn't send its list of supported readings (some adapters and
            # cars get this wrong): ask for each reading directly instead.
            self.log.info("No supported-PID list from the car; probing each reading")
            basics = ("RPM", "COOLANT_TEMP", "ENGINE_LOAD")
            if all(self.c.query(obd.commands[n], force=True).is_null() for n in basics):
                return  # the car isn't answering at all
            for name in POLL:
                if name == "WB_LAMBDA":
                    continue
                if not self.c.query(obd.commands[name], force=True).is_null():
                    self.cmds[name] = obd.commands[name]
            if self.cmds:
                wb = [p for p in ("O2_S1_WR_CURRENT", "O2_S1_WR_VOLTAGE")
                      if not self.c.query(obd.commands[p], force=True).is_null()]
        # Wideband (air-fuel) sensor: python-OBD only decodes its voltage or current,
        # so read the lambda bytes ourselves from the same PID.
        if wb:
            self.cmds["WB_LAMBDA"] = OBDCommand(
                "WB_LAMBDA", "Wideband lambda B1S1", obd.commands[wb[0]].command, 6,
                lambda m: (m[0].data[2] * 256 + m[0].data[3]) * 2 / 65536,
                ECU.ENGINE, True)

    def codes(self):
        """Returns (codes, misfires); codes is None if the car didn't answer.
        Each code is (code, "Stored"/"Pending", description, module), where module is
        the computer that reported it (Engine, Transmission, ...)."""
        self._check_link()
        out, answered = [], False
        for kind, cmd, mode in (("Stored", self.obd.commands.GET_DTC, 0x43),
                                ("Pending", self.obd.commands.GET_CURRENT_DTC, 0x47)):
            r = self.c.query(cmd, force=True)
            # python-OBD also passes on "NO DATA" and refusals (7F ..) as messages
            replies = [m for m in r.messages if bytes(m.data[:1]) == bytes([mode])]
            if kind == "Stored":
                answered = bool(replies) or self._no_codes_counted()
            for m in replies:
                module = self._module(m)
                for code, desc in self._decode_dtcs(m):
                    desc = (desc or "Manufacturer-specific code").replace("OBDResponse",
                                                                          "Response")
                    out.append((code, kind, desc, module))
        self._check_link()
        return (out if out or answered else None), self.misfires()

    def _no_codes_counted(self):
        """True if the car's status reading says it has no stored codes. Some older cars
        stay silent when asked for codes and there are none."""
        r = self.c.query(self.obd.commands.STATUS, force=True)
        return (any(bytes(m.data[:2]) == b"\x41\x01" for m in r.messages)
                and r.value is not None and r.value.DTC_count == 0 and not r.value.MIL)

    def _can(self):
        return self.c.interface.protocol_id() in ("6", "7", "8", "9")

    def _decode_dtcs(self, message):
        """Trouble codes in one module's reply. Done here because python-OBD drops the
        first code byte of pending codes on K-line and J1850 cars."""
        from obd.decoders import parse_dtc
        data = bytes(message.data)
        # CAN replies carry a count byte after the mode byte; python-OBD adds a fake one
        # for stored codes (mode 43) on older protocols, but not for pending ones (47)
        skip = 2 if self._can() or data[:1] == b"\x43" else 1
        payload = data[skip:]
        codes = []
        for i in range(0, len(payload) - 1, 2):
            dtc = parse_dtc((payload[i], payload[i + 1]))
            if dtc is not None:
                codes.append(dtc)
        return codes

    def _module(self, message):
        """Which computer sent this reply."""
        from obd.protocols import ECU
        if message.ecu == ECU.ENGINE:
            return "Engine"
        if message.ecu == ECU.TRANSMISSION:
            return "Transmission"
        tx = message.tx_id
        if tx is None:
            return "Unknown"
        if self.c.interface.protocol_id() in ("6", "8"):  # CAN 11-bit: replies from 7E8-7EF
            return {0: "Engine", 1: "Transmission"}.get(tx, f"Module 7E{8 + tx:X}")
        # CAN 29-bit and K-line/J1850 use the standard addresses 10 and 18
        return {0x10: "Engine", 0x11: "Engine", 0x18: "Transmission",
                0x19: "Transmission"}.get(tx, f"Module {tx:02X}")

    def misfires(self):
        """Per-cylinder misfire counts from Mode 06, or None if the car doesn't report them."""
        counts = {}
        for cyl in range(1, self.cylinders + 1):
            try:
                r = self.c.query(self.obd.commands[f"MONITOR_MISFIRE_CYLINDER_{cyl}"], force=True)
                test = r.value["MISFIRE_COUNT"] if r.value is not None else None
                if test is None or test.is_null():
                    return None
                v = test.value
                counts[cyl] = int(v.magnitude if hasattr(v, "magnitude") else v)
            except Exception:
                return None
        return counts

    def clear(self):
        """Clears the codes. Returns None if the car confirmed it, else what went wrong."""
        self._check_link()
        r = self.c.query(self.obd.commands.CLEAR_DTC, force=True)
        self._check_link()
        replies = [bytes(m.data) for m in r.messages]
        if any(d[:1] == b"\x44" for d in replies):
            return None
        if any(d[:1] == b"\x7f" for d in replies):
            return ("The car refused to clear the codes. Turn the engine off, leave the "
                    "ignition on, and try again.")
        if self._no_codes_counted():
            return None  # a "please wait" before the answer makes python-OBD drop both
        return ("The car didn't confirm that the codes were cleared. Turn the engine off, "
                "leave the ignition on, and try again.")

    def live(self, names=POLL):
        self._check_link()
        data = {}
        for name in names:
            cmd = self.cmds.get(name)
            if cmd is None:
                continue
            try:
                v = self.c.query(cmd, force=True).value
            except Exception as e:  # one bad reading shouldn't stop the others
                self.log.warning("Reading %s failed: %s", name, e)
                continue
            if v is None:
                continue
            if name == "FUEL_STATUS":
                data[name] = v[0] if isinstance(v, tuple) else str(v)
            elif hasattr(v, "magnitude"):
                data[name] = float(v.magnitude)
            elif isinstance(v, (int, float)):
                data[name] = float(v)
        self._check_link()
        self.failures = 0 if data else self.failures + 1
        if self.failures >= 5:
            self.failures = 0
            raise ConnectionLost("The car stopped answering (engine or ignition turned off). "
                                 "Turn it back on and press Connect.")
        return data

    def start_pull(self):
        pass

    def close(self):
        self.c.close()


class DemoCar:
    """Simulates a warm 1.6 with a small vacuum leak and a weak cylinder 2.
    It idles for 40 s, then holds 2500 rpm for 20 s, and repeats. During the
    full-throttle test it simulates a pull from 2500 to 6200 rpm."""
    name = "Demo data"
    summary = "Connected · Demo"

    def __init__(self):
        self.t0 = time.time()
        self.pull_t0 = None
        self._codes = [("P0171", "Stored", "System Too Lean (Bank 1)", "Engine"),
                       ("P0302", "Pending", "Cylinder 2 Misfire Detected", "Engine"),
                       ("P0741", "Pending", "Torque Converter Clutch Circuit Performance "
                        "or Stuck Off", "Transmission")]

    def codes(self):
        return list(self._codes), {1: 0, 2: 37, 3: 2, 4: 1}

    def clear(self):
        self._codes = []

    def start_pull(self):
        self.pull_t0 = time.time()

    def live(self, names=POLL):
        time.sleep(0.15 if names is FAST_POLL else 0.6)
        g = random.gauss
        if self.pull_t0 is not None:
            tp = time.time() - self.pull_t0
            if tp < 12:
                return self._pull(tp)
            self.pull_t0 = None
        t = time.time() - self.t0
        revving = (t % 60) > 40
        o2 = 0.45 + 0.4 * math.sin(t * 2.3) + g(0, 0.03)
        trim_s = g(-2, 1.5) if revving else g(6, 1.5)
        vals = {
            "RPM": g(2500, 30) if revving else g(735, 12),
            "SPEED": g(80, 2) if revving else 0.0,
            "SHORT_FUEL_TRIM_1": trim_s, "LONG_FUEL_TRIM_1": g(6, 0.2),
            "COOLANT_TEMP": g(90, 0.3), "MAF": g(12.5, 0.4) if revving else g(2.6, 0.1),
            "O2_B1S1": max(0.05, min(0.9, o2)), "O2_B1S2": g(0.65, 0.02),
            "WB_LAMBDA": g(1.0, 0.01), "COMMANDED_EQUIV_RATIO": 1.0,
            "TIMING_ADVANCE": g(28, 1) if revving else g(8, 4.5),
            "ENGINE_LOAD": g(22, 1) if revving else g(25, 1), "INTAKE_TEMP": g(31, 0.2),
            "THROTTLE_POS": g(18, 0.3) if revving else g(13, 0.1),
            "BAROMETRIC_PRESSURE": 101.0, "CONTROL_MODULE_VOLTAGE": g(14.1, 0.05),
            "RUN_TIME": 900 + t,
            "FUEL_STATUS": "Closed loop, using oxygen sensor feedback to determine fuel mix",
        }
        return {k: v for k, v in vals.items() if k in names}

    def _pull(self, tp):
        g = random.gauss
        if tp < 1 or tp > 10:
            return {"RPM": g(2400, 20), "MAF": 9.0, "THROTTLE_POS": 15.0,
                    "TIMING_ADVANCE": 25.0, "WB_LAMBDA": 1.0, "COMMANDED_EQUIV_RATIO": 1.0,
                    "INTAKE_TEMP": 32.0}
        rpm = 2500 + (tp - 1) * 410
        ve = 0.88 - 0.00000002 * (rpm - 4500) ** 2
        maf = 1.586 * 1.16 * rpm / 120 * ve
        return {"RPM": rpm, "MAF": maf + g(0, 1), "THROTTLE_POS": 84.0,
                "TIMING_ADVANCE": 16 + rpm / 400 + g(0, 0.5), "WB_LAMBDA": g(0.87, 0.01),
                "COMMANDED_EQUIV_RATIO": 0.86, "INTAKE_TEMP": 32.0}

    def close(self):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("OBD Scanner")
        self.geometry("1120x860")
        self.minsize(1040, 700)

        self.car = None
        self.live_on = False
        self.log_file = None
        self.log_writer = None
        self.codes_data = None    # None until the car has answered
        self.misfires = None
        self.history = []
        self.pull = None          # readings during the full-throttle test, or None
        self.pull_result = []
        self.last_diag = 0.0
        self.ports = {}           # label in the dropdown -> URL or device path
        self.connecting = None    # threading.Event to cancel a connection in progress
        self.trip = economy.Trip()
        self.jobs = queue.Queue()
        self.results = queue.Queue()

        self.settings = self._load_settings()
        self._build()
        self._set_connected(False)
        self._refresh_panels()
        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._drain)
        self.after(3000, self._watch_ports)
        self.protocol("WM_DELETE_WINDOW", self._quit)

    # ---------- layout ----------
    def _build(self):
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Adapter").pack(side="left")
        self.port = ttk.Combobox(top, state="readonly", width=28)
        self.port.pack(side="left", padx=(6, 2))
        ttk.Button(top, text="↻", width=3, command=self._refresh_ports).pack(side="left")
        self.scan_btn = ttk.Button(top, text="Find Bluetooth LE", command=self._scan_ble)
        self.scan_btn.pack(side="left", padx=(4, 0))
        self.proto = ttk.Combobox(top, state="readonly", width=20, values=list(PROTOCOLS))
        self.proto.current(1)
        self.proto.pack(side="left", padx=10)
        self.connect_btn = ttk.Button(top, text="Connect", command=self._toggle_connect)
        self.connect_btn.pack(side="left")
        ttk.Button(top, text="Ask Claude…", command=self._ask_claude).pack(side="right")
        ttk.Button(top, text="Save report", command=self._save_report).pack(side="right", padx=6)
        self._refresh_ports()

        car = ttk.Frame(self, padding=(10, 0, 10, 6))
        car.pack(fill="x")
        ttk.Label(car, text="Car").pack(side="left")
        self.engine = ttk.Combobox(car, state="readonly", width=40)
        self.engine.pack(side="left", padx=(20, 6))
        self.engine.bind("<<ComboboxSelected>>", self._engine_chosen)
        self.car_info = ttk.Label(car, foreground=GREY)
        self.car_info.pack(side="left", padx=6)
        self._fill_engines(self.settings.get("engine"))

        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True, padx=10)

        upper = ttk.Frame(panes)
        upper.columnconfigure(0, weight=3)
        upper.columnconfigure(1, weight=2)
        upper.rowconfigure(0, weight=1)
        panes.add(upper, weight=2)

        left = ttk.LabelFrame(upper, text="Trouble codes", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.codes = ttk.Treeview(left, columns=("code", "module", "kind", "desc"),
                                  show="headings", height=5)
        for col, text, width in (("code", "Code", 64), ("module", "Module", 100),
                                 ("kind", "Type", 66), ("desc", "Description", 240)):
            self.codes.heading(col, text=text)
            self.codes.column(col, width=width, stretch=(col == "desc"))
        self.codes.pack(fill="both", expand=True)
        self.misfire_lbl = ttk.Label(left, text="Misfire counts: –", padding=(0, 6, 0, 0))
        self.misfire_lbl.pack(fill="x")
        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=(6, 0))
        self.read_btn = ttk.Button(btns, text="Read codes", command=self._read_codes)
        self.read_btn.pack(side="left")
        self.clear_btn = ttk.Button(btns, text="Clear codes…", command=self._clear_codes)
        self.clear_btn.pack(side="left", padx=6)

        right = ttk.LabelFrame(upper, text="Live data", padding=8)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.live = ttk.Treeview(right, columns=("name", "value"), show="headings", height=12)
        self.live.heading("name", text="Reading")
        self.live.heading("value", text="Value")
        self.live.column("name", width=180)
        self.live.column("value", width=160, anchor="e")
        self.live.tag_configure("warn", foreground=RED)
        for key, label in LIVE_ROWS:
            self.live.insert("", "end", iid=key, values=(label, "–"))
        self.live.pack(fill="both", expand=True)
        opts = ttk.Frame(right)
        opts.pack(fill="x", pady=(8, 0))
        self.live_var = tk.BooleanVar()
        self.live_chk = ttk.Checkbutton(opts, text="Update live", variable=self.live_var,
                                        command=self._toggle_live)
        self.live_chk.pack(side="left")
        self.log_var = tk.BooleanVar()
        self.log_chk = ttk.Checkbutton(opts, text="Record to CSV", variable=self.log_var,
                                       command=self._toggle_log)
        self.log_chk.pack(side="left", padx=10)

        tabs = self.tabs = ttk.Notebook(panes)
        panes.add(tabs, weight=3)
        tabs.add(self._build_shake(tabs), text="Shake check")
        tabs.add(self._build_tips(tabs), text="Diagnosis and tips")
        tabs.add(self._build_perf(tabs), text="Performance vs stock")
        tabs.add(self._build_economy(tabs), text="Fuel economy")

        bar = ttk.Frame(self, padding=(10, 6, 10, 8))
        bar.pack(fill="x", side="bottom", before=panes)  # always visible, even when small
        self.conn_dot = tk.Label(bar, text="●", fg=GREY, font=("TkDefaultFont", 14))
        self.conn_dot.pack(side="left", anchor="n")
        self.conn_lbl = ttk.Label(bar, text="Not connected", font=("TkDefaultFont", 0, "bold"))
        self.conn_lbl.pack(side="left", anchor="n", padx=(4, 12), pady=(3, 0))
        self.status = tk.StringVar(value="Pick your adapter and press Connect.")
        msg = ttk.Label(bar, textvariable=self.status, anchor="w", justify="left")
        msg.pack(side="left", fill="x", expand=True, pady=(3, 0))
        # wrap long messages instead of cutting them off at the window edge
        bar.bind("<Configure>", lambda e: msg.config(
            wraplength=max(200, e.width - self.conn_lbl.winfo_width() - 60)))

    def _build_shake(self, parent):
        f = ttk.Frame(parent, padding=8)
        ttk.Label(f, wraplength=1000, justify="left", text=(
            "What the engine computer can rule out. For the most complete check: warm the "
            "engine fully, idle 2 minutes, hold 2500 rpm for 30 seconds, then idle again."
        )).pack(fill="x", pady=(0, 6))
        self.shake = ttk.Treeview(f, columns=("cause", "status", "evidence"), show="headings")
        for col, text, width in (("cause", "Possible cause", 400), ("status", "Status", 110),
                                 ("evidence", "What the data shows", 520)):
            self.shake.heading(col, text=text, anchor="w")
            self.shake.column(col, width=width, stretch=(col == "evidence"))
        for status, colour in STATUS_COLOUR.items():
            self.shake.tag_configure(status, foreground=colour)
        self.shake.bind("<<TreeviewSelect>>", self._show_shake_detail)
        self.shake.pack(fill="both", expand=True)
        self.shake_detail = ttk.Label(f, wraplength=1000, justify="left", foreground="#444444",
                                      text="Select a row to see the full details.")
        self.shake_detail.pack(fill="x", pady=(6, 0))
        return f

    def _show_shake_detail(self, _e=None):
        sel = self.shake.selection()
        if sel:
            cause, status, evidence = self.shake.item(sel[0], "values")
            self.shake_detail.config(text=f"{cause}: {status}. {evidence}")

    def _build_tips(self, parent):
        f = ttk.Frame(parent, padding=8)
        self.tips = tk.Text(f, wrap="word", height=12, relief="flat", padx=8, pady=6,
                            background="#fbfbfb", foreground="#1c1c1c",
                            highlightthickness=0, cursor="arrow")
        sb = ttk.Scrollbar(f, command=self.tips.yview)
        self.tips.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tips.pack(fill="both", expand=True)
        base = ("Helvetica", 13)
        self.tips.tag_configure("title", font=(base[0], base[1], "bold"), spacing1=8)
        self.tips.tag_configure("why", font=base, foreground="#555555", lmargin1=22, lmargin2=22)
        self.tips.tag_configure("tip", font=base, lmargin1=22, lmargin2=36, spacing1=2)
        for level, colour in LEVEL_COLOUR.items():
            self.tips.tag_configure(level, foreground=colour, font=(base[0], base[1] + 2))
        self.tips.tag_configure("note", font=(base[0], base[1] - 2), foreground=GREY,
                                spacing1=12)
        self.tips.configure(state="disabled")
        return f

    def _build_perf(self, parent):
        f = ttk.Frame(parent, padding=8)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 6))
        self.pull_btn = ttk.Button(bar, text="Start full-throttle test",
                                   command=self._toggle_pull)
        self.pull_btn.pack(side="left")
        ttk.Label(bar, foreground=GREY, text="Stock values come from the Car chosen at the "
                  "top.").pack(side="left", padx=10)
        ttk.Label(f, foreground=GREY, wraplength=1000, justify="left", text=(
            "Full-throttle test: only on a safe, closed or legal stretch of road, with a "
            "passenger operating the laptop. Warm engine, 3rd gear, floor it from about "
            "2000 rpm to near the rev limit, then lift off; the test stops by itself."
        )).pack(fill="x", pady=(0, 6))

        self.perf = ttk.Treeview(f, columns=("yours", "stock", "verdict"), show="tree headings")
        self.perf.heading("#0", text="Measurement", anchor="w")
        self.perf.column("#0", width=360)
        for col, text, width in (("yours", "Your car", 260), ("stock", "Stock / typical", 170),
                                 ("verdict", "Verdict", 110)):
            self.perf.heading(col, text=text, anchor="w")
            self.perf.column(col, width=width)
        for _, (label, colour) in VERDICT.items():
            self.perf.tag_configure(label, foreground=colour)
        self.perf.tag_configure("section", font=("Helvetica", 13, "bold"))
        self.perf.bind("<<TreeviewSelect>>", self._show_perf_note)
        self.perf.pack(fill="both", expand=True)
        self.perf_note = ttk.Label(f, wraplength=1000, justify="left", foreground="#444444",
                                   text="Select a row to see what it means.")
        self.perf_note.pack(fill="x", pady=(6, 0))
        self.perf_notes = {}
        return f

    def _build_economy(self, parent):
        f = ttk.Frame(parent, padding=8)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Units").pack(side="left")
        self.units = ttk.Combobox(bar, state="readonly", width=11, values=economy.UNITS)
        self.units.set(self.settings.get("units", economy.UNITS[0]))
        self.units.bind("<<ComboboxSelected>>", lambda _e: (self._save_settings(),
                                                             self._render_economy()))
        self.units.pack(side="left", padx=6)
        ttk.Label(bar, text="Calibration %").pack(side="left", padx=(16, 0))
        self.calib = tk.StringVar(value=str(self.settings.get("calibration", "100")))
        sp = ttk.Spinbox(bar, from_=70, to=130, increment=1, width=5, textvariable=self.calib,
                         command=self._save_settings)
        sp.bind("<FocusOut>", lambda _e: self._save_settings())
        sp.pack(side="left", padx=6)
        ttk.Button(bar, text="Reset trip", command=lambda: (self.trip.reset(),
                                                             self._render_economy())
                   ).pack(side="left", padx=16)

        grid = ttk.Frame(f)
        grid.pack(fill="x")
        self.eco = {}
        big = ("Helvetica", 22, "bold")
        for i, (key, label) in enumerate((("instant", "Right now"), ("average", "Trip average"),
                                          ("stock", "Official combined rating"))):
            ttk.Label(grid, text=label, foreground=GREY).grid(row=0, column=i, sticky="w",
                                                              padx=(0, 40))
            self.eco[key] = ttk.Label(grid, text="–", font=big)
            self.eco[key].grid(row=1, column=i, sticky="w", padx=(0, 40))
        self.eco["details"] = ttk.Label(f, text="", padding=(0, 10, 0, 0))
        self.eco["details"].pack(fill="x")
        self.eco["tips"] = ttk.Label(f, text="", wraplength=1000, justify="left",
                                     foreground="#444444")
        self.eco["tips"].pack(fill="x", pady=(4, 0))
        ttk.Label(f, foreground=GREY, wraplength=1000, justify="left", text=(
            "Fuel use is worked out from the air flow sensor and air-fuel ratio, usually "
            "within 5–10%. To calibrate: fill the tank, reset the trip, drive, fill up again, "
            "then set Calibration % to (litres you put in ÷ trip fuel used) × 100."
        )).pack(fill="x", side="bottom")
        return f

    def _calibration(self):
        try:
            return max(50.0, min(150.0, float(self.calib.get()))) / 100
        except (ValueError, AttributeError):
            return 1.0

    def _render_economy(self):
        unit, t = self.units.get(), self.trip
        if t.instant_l100 is not None:
            self.eco["instant"].config(text=economy.fmt(t.instant_l100, unit))
        elif t.instant_lph is not None:
            self.eco["instant"].config(text=f"{t.instant_lph:.2f} L/h (stopped)")
        else:
            self.eco["instant"].config(text="–")
        avg = t.average_l100
        stock = economy.STOCK.get(self.engine.get())
        colour = ""
        if avg is not None and stock:
            colour = GREEN if avg <= stock * 1.15 else AMBER if avg <= stock * 1.4 else RED
        self.eco["average"].config(text=economy.fmt(avg, unit), foreground=colour)
        self.eco["stock"].config(text=economy.fmt(stock, unit) if stock else "–")
        mins = int(t.seconds // 60)
        self.eco["details"].config(text=(
            f"Trip: {t.distance_km:.1f} km in {mins} min   ·   fuel used {t.fuel_l:.2f} L "
            f"({t.idle_fuel_l:.2f} L while stopped)   ·   engine: {self.engine.get()}"))
        self.eco["tips"].config(text="\n".join(
            "• " + x for x in economy.tips(t, self.engine.get(), unit, self.history,
                                           self._spec()["fuel"])))

    def _load_settings(self):
        try:
            settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except Exception:
            settings = {}
        old = settings.get("engine")
        settings["engine"] = performance.OLD_NAMES.get(old, old)
        if settings.get("custom_engine"):
            try:
                self._register_custom(settings["custom_engine"])
            except Exception:
                settings.pop("custom_engine")
        return settings

    # ---------- which car ----------
    def _register_custom(self, c):
        """Adds the user's own car to the engine list; returns its name."""
        for name in [n for n, s in performance.ENGINES.items() if s.get("custom")]:
            del performance.ENGINES[name]
            economy.STOCK.pop(name, None)
        name, spec = performance.custom_engine(c)
        performance.ENGINES[name] = spec
        if c.get("economy"):
            economy.STOCK[name] = float(c["economy"])
        return name

    def _fill_engines(self, choose=None):
        names = list(performance.ENGINES)
        self.engine["values"] = names + [performance.OTHER]
        self.engine.set(choose if choose in names else names[0])
        self.engine_prev = self.engine.get()
        self.car_info.config(text=performance.spec_text(self.engine.get()).split(": ", 1)[-1]
                             + "  ·  stock values, fuel type and cylinder count used by the "
                               "checks")

    def _spec(self):
        return performance.ENGINES[self.engine.get()]

    def _engine_chosen(self, _e=None):
        if self.engine.get() == performance.OTHER:
            self.engine.set(self.engine_prev)
            self._car_dialog()
            return
        self._engine_changed()

    def _engine_changed(self):
        self._fill_engines(self.engine.get())
        if self.car is not None and hasattr(self.car, "cylinders"):
            self.car.cylinders = self._spec()["cylinders"]
        self._save_settings()
        self._refresh_panels(True)

    def _car_dialog(self):
        c = dict(self.settings.get("custom_engine") or {})
        win = tk.Toplevel(self)
        win.title("Other car")
        win.transient(self)
        win.resizable(False, False)
        f = ttk.Frame(win, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=420, justify="left", text=(
            "Describe your car so the app compares it with the right stock values. The "
            "registration document or the owner's manual has these figures.")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        v = {k: tk.StringVar(value=str(c.get(k, d))) for k, d in (
            ("name", ""), ("litres", ""), ("power", ""), ("power_unit", "kW"),
            ("fuel", "petrol"), ("cylinders", "4"), ("economy", ""))}
        turbo = tk.BooleanVar(value=bool(c.get("turbo")))
        def cell(i, label, widget_fn, extra=None):
            """One row: label, then the input with its unit or hint right beside it."""
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3)
            box = ttk.Frame(f)
            box.grid(row=i, column=1, sticky="w", padx=(10, 0))
            widget_fn(box).pack(side="left")
            if isinstance(extra, str):
                ttk.Label(box, text=extra, foreground=GREY).pack(side="left", padx=6)
            elif extra:
                extra(box).pack(side="left", padx=6)
        cell(1, "Name (optional)", lambda b: ttk.Entry(b, textvariable=v["name"], width=26),
             "e.g. Golf TDI")
        cell(2, "Engine size", lambda b: ttk.Entry(b, textvariable=v["litres"], width=7),
             "litres, e.g. 1.8")
        cell(3, "Power", lambda b: ttk.Entry(b, textvariable=v["power"], width=7),
             lambda b: ttk.Combobox(b, textvariable=v["power_unit"], width=4,
                                    state="readonly", values=list(performance.POWER_UNITS)))
        cell(4, "Fuel", lambda b: ttk.Combobox(b, textvariable=v["fuel"], width=7,
                                               state="readonly", values=["petrol", "diesel"]))
        cell(5, "Cylinders", lambda b: ttk.Spinbox(b, textvariable=v["cylinders"], from_=1,
                                                   to=12, width=5))
        cell(6, "Turbo", lambda b: ttk.Checkbutton(b, variable=turbo))
        cell(7, "Official economy", lambda b: ttk.Entry(b, textvariable=v["economy"], width=7),
             "L/100 km combined (optional)")
        rows = range(7)
        err = ttk.Label(f, foreground=RED, wraplength=420)
        err.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="w")

        def save():
            try:
                new = {k: x.get().strip() for k, x in v.items()}
                new["litres"] = float(new["litres"].replace(",", "."))
                new["power"] = float(new["power"].replace(",", "."))
                new["cylinders"] = int(new["cylinders"])
                new["economy"] = (float(new["economy"].replace(",", "."))
                                  if new["economy"] else None)
                if not (0.5 <= new["litres"] <= 8 and 20 <= new["power"] <= 800
                        and 1 <= new["cylinders"] <= 12):
                    raise ValueError
                if new["economy"] is not None and not 2 <= new["economy"] <= 30:
                    raise ValueError
            except ValueError:
                err.config(text="Please enter the engine size in litres (0.5–8), the power "
                                "(20–800) and the number of cylinders (1–12). Economy, if "
                                "given, is in litres per 100 km (2–30).")
                return
            new["turbo"] = turbo.get()
            self.settings["custom_engine"] = new
            name = self._register_custom(new)
            win.destroy()
            self.engine.set(name)
            self._engine_changed()
        btns = ttk.Frame(f)
        btns.grid(row=len(rows) + 2, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=save).pack(side="right", padx=6)
        self.car_save = save  # for tests
        win.bind("<Return>", lambda _e: save())
        win.bind("<Escape>", lambda _e: win.destroy())
        self.car_win = win  # for tests
        win.after(50, win.grab_set)

    def _save_settings(self):
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            self.settings.update(engine=self.engine.get(), units=self.units.get(),
                                 calibration=self.calib.get())
            SETTINGS.write_text(json.dumps(self.settings), encoding="utf-8")
        except Exception:
            pass

    def _refresh_ports(self, ble=None):
        if ble is not None:
            self.ports = {k: v for k, v in self.ports.items() if not v.startswith("ble://")}
            for name, addr, _likely in ble:
                self.ports[f"BLE: {name}"] = f"ble://{addr}"
        before = {v for v in self.ports.values() if not v.startswith("ble://")}
        self.ports = {k: v for k, v in self.ports.items() if v.startswith("ble://")}
        self.ports.update(dict(port_choices()))
        self.ports[DEMO_PORT] = DEMO_PORT
        labels = list(self.ports)
        self.port["values"] = labels
        last = getattr(self, "settings", {}).get("last_port")
        by_path = {v: k for k, v in self.ports.items()}
        last = by_path.get(last, last)  # older versions saved the device path
        if self.port.get() not in labels:
            self.port.set(last if last in labels else labels[0])
        return [k for k, v in self.ports.items()
                if v not in before and not v.startswith("ble://") and v != DEMO_PORT]

    def _watch_ports(self):
        """Notices a USB adapter being plugged in or out while not connected."""
        if self.car is None and self.connecting is None and str(self.port["state"]) != "disabled":
            had = set(self.ports.values())
            new = self._refresh_ports()
            usb = [n for n in new if self.ports[n] not in had]
            if usb:
                self.port.set(usb[0])
                self._set_conn("idle", "Not connected")
                self.status.set(f"Adapter plugged in: {usb[0]}. Press Connect.")
            elif (self.port.get() == DEMO_PORT and had - set(self.ports.values())
                  and self.conn_lbl.cget("text") == "Not connected"):  # keep error messages
                self.status.set("The adapter was unplugged.")
        self.after(3000, self._watch_ports)

    def _set_conn(self, state, text):
        """Connection indicator: idle (grey), busy (blue), ok (green), error (red)."""
        colour = {"idle": GREY, "busy": BLUE, "ok": GREEN, "error": RED}[state]
        self.conn_dot.config(fg=colour)
        self.conn_lbl.config(text=text)

    def _set_connected(self, on):
        state = "normal" if on else "disabled"
        for w in (self.read_btn, self.clear_btn, self.live_chk, self.log_chk, self.pull_btn):
            w.config(state=state)
        self.connect_btn.config(text="Disconnect" if on else "Connect", state="normal")
        self.scan_btn.config(state="disabled" if on else "normal")
        self.port.config(state="disabled" if on else "readonly")
        self.proto.config(state="disabled" if on else "readonly")

    # ---------- panels ----------
    def _refresh_panels(self, force=False):
        if not force and time.time() - self.last_diag < 2:
            return
        self.last_diag = time.time()
        if self.car is None and not self.history:
            findings = [diagnosis.Finding(
                diagnosis.INFO, "Not connected",
                "Choose your car at the top (“Other car…” if it isn't listed), plug the "
                "adapter in, turn the ignition on, pick the adapter and press Connect. "
                "Bluetooth LE adapters appear after “Find Bluetooth LE”. Choose "
                "“Demo (no car)” to try the app without the car.")]
        else:
            findings = diagnosis.diagnose(self.codes_data, self.history, self.misfires,
                                          self._spec())
        self._render_findings(findings)
        self._render_shake(diagnosis.shake_checklist(self.codes_data, self.history,
                                                     self.misfires, self._spec()))
        self._render_perf()
        self._render_economy()

    def _render_findings(self, findings):
        y = self.tips.yview()[0]
        self.tips.configure(state="normal")
        self.tips.delete("1.0", "end")
        for f in findings:
            self.tips.insert("end", "● ", f.level)
            self.tips.insert("end", f.title + "\n", "title")
            if f.why:
                self.tips.insert("end", f.why + "\n", "why")
            for t in f.tips:
                self.tips.insert("end", "– " + t + "\n", "tip")
        self.tips.insert("end", "Tips are guidance based on typical values, not a definitive "
                                "diagnosis. Generic OBD-II data can't see ABS, airbag or other "
                                "Suzuki-specific modules, or mechanical parts like mounts.",
                         "note")
        self.tips.configure(state="disabled")
        self.tips.yview_moveto(y)

    def _render_shake(self, causes):
        sel = self.shake.selection()
        sel = self.shake.index(sel[0]) if sel else None
        self.shake.delete(*self.shake.get_children())
        for c in causes:
            self.shake.insert("", "end", values=(c.name, c.status, c.evidence), tags=(c.status,))
        rows = self.shake.get_children()
        if sel is not None and sel < len(rows):
            self.shake.selection_set(rows[sel])

    def _render_perf(self):
        sel = self.perf.selection()
        self.perf.delete(*self.perf.get_children())
        self.perf_notes = {}
        engine = self.engine.get()
        sections = [("everyday", "Idle and everyday driving",
                     performance.everyday_metrics(self.history, engine))]
        if self.pull is not None:
            sections.append(("pull", "Full-throttle test", [performance.Metric(
                "Recording…", f"{len(self.pull)} readings", "", performance.NONE)]))
        elif self.pull_result:
            sections.append(("pull", "Full-throttle test",
                             performance.full_throttle_metrics(self.pull_result, engine)))
        for sid, title, metrics in sections:
            self.perf.insert("", "end", iid=sid, text=title, open=True, tags=("section",))
            for i, m in enumerate(metrics):
                label, _ = VERDICT[m.verdict]
                iid = f"{sid}-{i}"
                self.perf.insert(sid, "end", iid=iid, text=m.name,
                                 values=(m.yours, m.stock, label), tags=(label,))
                self.perf_notes[iid] = m.note
        if sel and self.perf.exists(sel[0]):
            self.perf.selection_set(sel[0])

    def _show_perf_note(self, _e=None):
        sel = self.perf.selection()
        note = self.perf_notes.get(sel[0], "") if sel else ""
        self.perf_note.config(text=note or "Select a row to see what it means.")

    # ---------- background worker ----------
    # All adapter traffic happens on this one thread; the UI only reads results.
    def _run(self, fn, done):
        self.jobs.put((fn, done))

    def _worker(self):
        while True:
            try:
                fn, done = self.jobs.get(timeout=0.1)
            except queue.Empty:
                car = self.car
                if not (self.live_on and car):
                    continue
                names = FAST_POLL if self.pull is not None else POLL
                fn, done = (lambda: car.live(names)), self._show_live
            try:
                self.results.put((done, fn(), None))
            except Exception as e:  # shown to the user by _drain
                self.results.put((done, None, e))

    def _drain(self):
        try:
            while True:
                done, value, err = self.results.get_nowait()
                if err:
                    self._error(err)
                else:
                    done(value)
        except queue.Empty:
            pass
        finally:  # keep going even if one result couldn't be shown
            self.after(50, self._drain)

    def _error(self, err):
        self.scan_btn.config(text="Find Bluetooth LE")
        if isinstance(err, Cancelled):
            self._connect_finished()
            self._set_conn("idle", "Not connected")
            self.status.set("Connection cancelled.")
            return
        if self.connecting is not None:  # the connection attempt failed
            self._connect_finished()
            self._set_conn("error", "Couldn't connect")
            self.status.set(f"{err} Details are in debug.log; “Ask Claude…” includes it.")
            return
        if isinstance(err, ConnectionLost) and self.car is not None:
            self._disconnect()
            self._set_conn("error", "Connection lost")
            self.status.set(str(err))
            return
        self.status.set(f"Error: {err}")
        if self.car is None:
            self._set_connected(False)
        elif self.live_on:  # stop polling so the same error does not repeat
            self.live_var.set(False)
            self._toggle_live()

    # ---------- actions ----------
    def _scan_ble(self):
        if not bluetooth_allowed():
            messagebox.showerror(
                "Bluetooth permission missing",
                "This copy of the app was built without the Bluetooth permission macOS "
                "requires, so macOS would close it.\n\nRebuild it with the latest "
                "build_mac_app.sh, or run “Run OBD Scanner.command” instead.")
            return
        self.scan_btn.config(state="disabled", text="Searching…")
        self.status.set("Searching for Bluetooth LE devices for 6 seconds…")

        def scan():
            try:
                import obdble
            except ImportError as e:
                raise RuntimeError("Bluetooth LE needs the 'bleak' package: "
                                   "pip3 install bleak") from e
            return obdble.scan()
        self._run(scan, self._scanned)

    def _scanned(self, found):
        self.scan_btn.config(text="Find Bluetooth LE")
        self._refresh_ports(ble=found)
        if self.car is not None or self.connecting is not None:
            return  # connected while the search was running
        self.scan_btn.config(state="normal")
        likely = [f for f in found if f[2]]
        if likely:
            self.port.set(f"BLE: {likely[0][0]}")
            self.status.set(f"Found {len(found)} Bluetooth LE device(s); selected "
                            f"“{likely[0][0]}”, which looks like an OBD adapter. Press Connect.")
        elif found:
            self.status.set(f"Found {len(found)} Bluetooth LE device(s), but none is named "
                            "like an OBD adapter. Open the Adapter list and pick yours (BLE: …).")
        else:
            self.status.set("No Bluetooth LE devices found. Is the adapter plugged in, with "
                            "the ignition on, and Bluetooth allowed for this app?")

    def _disconnect(self):
        self.pull = None
        self.live_var.set(False)
        self.log_var.set(False)
        self._toggle_live()
        self._toggle_log()
        car, self.car = self.car, None
        self._run(car.close, lambda _: None)
        self._set_connected(False)
        self.pull_btn.config(text="Start full-throttle test")

    def _toggle_connect(self):
        if self.connecting is not None:  # Cancel
            self.connecting.set()
            self.connect_btn.config(state="disabled")
            self.status.set("Cancelling… (finishing the current step, a few seconds)")
            return
        if self.car:
            self._disconnect()
            self._set_conn("idle", "Not connected")
            self.status.set("Disconnected.")
            return
        label, protocol = self.port.get(), PROTOCOLS[self.proto.get()]
        port = self.ports.get(label, label)
        cancel = self.connecting = threading.Event()
        self.connect_start = time.time()
        self.connect_btn.config(text="Cancel", state="normal")
        for w in (self.scan_btn, self.port, self.proto):
            w.config(state="disabled")
        self._set_conn("busy", "Connecting…")
        self.status.set(f"Connecting to {label}…")
        self._tick_connecting()
        link = self.settings.get("car_link")
        preferred = tuple(link) if link and protocol in (None, "6") else None

        def progress(msg):  # called from the worker thread
            self.results.put((self._progress, msg, None))
        self._run(lambda: DemoCar() if port == DEMO_PORT
                  else RealCar(port, protocol, preferred, label, progress, cancel),
                  self._connected)

    def _progress(self, msg):
        if self.connecting is not None and not self.connecting.is_set():
            self.status.set(msg)

    def _tick_connecting(self):
        if self.connecting is None:
            return
        secs = int(time.time() - self.connect_start)
        self._set_conn("busy", f"Connecting… {secs} s")
        self.after(1000, self._tick_connecting)

    def _connect_finished(self):
        self.connecting = None
        self._set_connected(False)

    def _connected(self, car):
        cancelled = self.connecting is not None and self.connecting.is_set()
        self.connecting = None
        if cancelled:  # finished just as the user pressed Cancel
            self._run(car.close, lambda _: None)
            self._set_connected(False)
            self._set_conn("idle", "Not connected")
            self.status.set("Connection cancelled.")
            return
        self.car = car
        if hasattr(car, "cylinders"):
            car.cylinders = self._spec()["cylinders"]
        if not isinstance(car, DemoCar):
            self.settings["last_port"] = self.port.get()  # preselect it next time
            if car.link:
                self.settings["car_link"] = list(car.link)  # how this car talks
            self._save_settings()
        self.history, self.pull, self.pull_result = [], None, []
        self.codes_data = self.misfires = None  # may be a different car
        self.codes.delete(*self.codes.get_children())
        self.trip.reset()
        self._set_connected(True)
        self._set_conn("ok", car.summary)
        self.status.set(f"Connected to {car.name}. Reading trouble codes…")
        self._read_codes()
        self.live_var.set(True)
        self._toggle_live()

    def _read_codes(self):
        self.status.set("Reading codes…")
        self._run(self.car.codes, self._show_codes)

    def _show_codes(self, result):
        if self.car is None:
            return  # disconnected in the meantime
        codes, misfires = result
        self.codes_data, self.misfires = codes, misfires
        self.codes.delete(*self.codes.get_children())
        for code, kind, desc, *module in codes or []:
            self.codes.insert("", "end", values=(code, module[0] if module else "Engine",
                                                 kind, desc))
        if misfires is None:
            self.misfire_lbl.config(text="Misfire counts: not reported by this car")
        else:
            self.misfire_lbl.config(text="Misfire counts: " + "   ".join(
                f"cyl {c}: {n}" for c, n in misfires.items()))
        self._refresh_panels(force=True)
        if codes is None:
            self.status.set("The car didn't answer the trouble-code request, so codes are "
                            "unknown (not the same as no codes). Try Read codes again.")
            return
        self.status.set((f"{len(codes)} trouble code{'s' * (len(codes) > 1)} found: see "
                         "the list and the "
                         "Diagnosis and tips tab." if codes else "No trouble codes stored.")
                        + (" Live data is updating." if self.live_on else ""))

    def _clear_codes(self):
        if not messagebox.askyesno(
                "Clear trouble codes?",
                "This erases stored codes and freeze-frame data and resets the "
                "emissions readiness monitors.\n\nDo it with the ignition on and the "
                "engine off. A real fault will come back.", icon="warning"):
            return
        self.status.set("Clearing codes…")
        self._run(self.car.clear, self._cleared)

    def _cleared(self, problem):
        if self.car is None:
            return  # disconnected in the meantime
        if problem:
            self.status.set(problem)
        else:
            self._read_codes()

    def _toggle_live(self):
        self.live_on = self.live_var.get()

    def _toggle_pull(self):
        if self.pull is None:
            self.pull, self.pull_result = [], []
            self.pull_t0 = time.time()
            self.live_var.set(True)
            self._toggle_live()
            self._run(self.car.start_pull, lambda _: None)
            self.pull_btn.config(text="Stop test")
            self.status.set("Recording the full-throttle test (fast readings, up to "
                            f"{TEST_SECONDS} s). Floor it now; press Stop when done.")
        else:
            self.pull_result, self.pull = self.pull, None
            self.pull_btn.config(text="Start full-throttle test")
            self.status.set(f"Full-throttle test finished: {len(self.pull_result)} readings.")
        self._refresh_panels(force=True)

    def _show_live(self, data):
        if not self.live_on:
            return
        if self.pull is not None:
            self.pull.append(data)
            tps = [r["THROTTLE_POS"] for r in self.pull if "THROTTLE_POS" in r]
            released = (len(tps) > 6 and max(tps) >= 55
                        and all(t < max(tps) - 30 for t in tps[-3:]))
            if released or time.time() - self.pull_t0 > TEST_SECONDS:
                self._toggle_pull()
            else:
                self._update_live_table(data)
                self._refresh_panels()
            return
        self._update_live_table(data)
        data["_t"] = time.time()
        self.history.append(data)
        self.trip.update(data, calibration=self._calibration(), fuel=self._spec()["fuel"])
        del self.history[:-HISTORY_LEN]
        if self.log_writer:
            self.log_writer.writerow([datetime.now().isoformat(timespec="seconds")]
                                     + [data.get(n, "") for n in POLL])
            self.log_file.flush()
        self._refresh_panels()

    def _update_live_table(self, data):
        shown = display_rows(data)
        for key, _ in LIVE_ROWS:
            if key not in shown and self.pull is not None:
                continue  # not polled during the test; keep the last value
            self.live.set(key, "value", shown.get(key, "n/a"))
            num = data.get(key)
            warn = key in TRIMS and isinstance(num, float) and abs(num) > TRIM_LIMIT
            self.live.item(key, tags=("warn",) if warn else ())

    def _toggle_log(self):
        if self.log_var.get():
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            path = LOG_DIR / f"obd-{datetime.now():%Y%m%d-%H%M%S}.csv"
            self.log_file = open(path, "w", newline="")
            self.log_writer = csv.writer(self.log_file)
            self.log_writer.writerow(["time"] + POLL)
            self.live_var.set(True)
            self._toggle_live()
            self.status.set(f"Recording to {path}")
        elif self.log_file:
            self.log_file.close()
            self.log_file = self.log_writer = None

    def _report_text(self):
        engine = self.engine.get()
        spec = self._spec()
        lines = [f"Car: {performance.spec_text(engine)}", "",
                 diagnosis.report(self.codes_data, self.history, self.misfires, spec), "",
                 "Shake check:"]
        for c in diagnosis.shake_checklist(self.codes_data, self.history, self.misfires, spec):
            lines.append(f"  [{c.status}] {c.name}: {c.evidence}")
        unit, t = self.units.get(), self.trip
        lines += ["", "Fuel economy (this trip):",
                  f"  Average: {economy.fmt(t.average_l100, unit)} over {t.distance_km:.1f} km, "
                  f"{t.fuel_l:.2f} L used ({t.idle_fuel_l:.2f} L idling)"]
        lines += [f"  - {tip}" for tip in economy.tips(t, engine, unit, self.history,
                                                       spec["fuel"])]
        lines += ["", f"Performance vs stock ({engine}):"]
        metrics = performance.everyday_metrics(self.history, engine)
        if self.pull_result:
            metrics += performance.full_throttle_metrics(self.pull_result, engine)
        for m in metrics:
            lines.append(f"  {m.name}: {m.yours} (stock {m.stock}) "
                         f"{VERDICT[m.verdict][0]}" + (f" | {m.note}" if m.note else ""))
        return "\n".join(lines) + "\n"

    def _save_report(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"report-{datetime.now():%Y%m%d-%H%M%S}.txt"
        path.write_text(self._report_text(), encoding="utf-8")
        self.status.set(f"Report saved to {path}")

    # ---------- share with Claude ----------
    def _ask_claude(self):
        win = tk.Toplevel(self)
        win.title("Ask Claude to analyse the data")
        win.transient(self)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=560, justify="left", text=(
            "Describe the symptoms and any recent work on the car. The app adds the full "
            "report and the raw readings, copies everything to the clipboard and opens "
            f"Claude in your browser: paste it into a new chat ({PASTE_KEYS}) and send.")).pack(fill="x")
        notes = tk.Text(f, width=72, height=9, wrap="word", font=("Helvetica", 13),
                        relief="solid", borderwidth=1)
        notes.insert("1.0", self.settings.get("claude_notes", ""))
        notes.pack(fill="both", expand=True, pady=10)
        ttk.Label(f, foreground=GREY, wraplength=560, justify="left", text=(
            "For example: when it happens (cold start, idle, in gear, at speed), how it feels, "
            "and parts replaced recently.")).pack(fill="x")
        btns = ttk.Frame(f)
        btns.pack(fill="x", pady=(10, 0))

        def go():
            text = notes.get("1.0", "end").strip()
            self.settings["claude_notes"] = text
            self._save_settings()
            win.destroy()
            self._share_with_claude(text)
        ttk.Button(btns, text="Copy and open Claude", command=go).pack(side="right")
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=6)
        notes.focus_set()

    def _analysis_bundle(self, notes):
        car = performance.spec_text(self.engine.get())
        if self.engine.get().startswith("Suzuki SX4"):
            car = f"2012 {car}"
        link = getattr(self.car, "protocol", None)
        if not self.history and not self.codes_data:
            data_note = "(No live data was recorded; the app wasn't connected to the car.)"
        else:
            data_note = ""
        parts = [
            "I'm diagnosing my car with my own OBD-II scanner app (ELM327 adapter, generic "
            f"OBD-II / SAE J1979 data{f' over {link}' if link else ''}). Car: {car}.",
            "",
            "Please analyse all of the data below as a whole: what is most likely causing the "
            "symptoms, what you can rule out, anything that looks abnormal or inconsistent, and "
            "what I should check or fix first (cheapest and most likely first). Say how sure "
            "you are and what extra test would confirm it.",
            "",
            "## My notes",
            notes or "(none)",
            "",
            "## App report (codes, findings, shake check, fuel economy, performance vs stock)",
            "The app's verdicts use typical thresholds; treat them as hints, not facts.",
            "",
            self._report_text(),
        ]
        cols = [c for c in POLL if any(c in r for r in self.history)]
        if self.history:
            rows = self.history[-300:]
            t0 = rows[0].get("_t", 0)
            parts += ["## Raw live readings (oldest first, about one row per second)",
                      "Units: rpm, km/h, fuel trims %, °C, MAF g/s, O2 V, lambda (WB_LAMBDA, "
                      "COMMANDED_EQUIV_RATIO), timing ° BTDC, load %, throttle %, kPa, V, s.",
                      "", "```csv", ",".join(["t_s"] + cols)]
            for r in rows:
                vals = [f"{r.get('_t', t0) - t0:.1f}"]
                for c in cols:
                    v = r.get(c, "")
                    vals.append(f"{v:.3g}" if isinstance(v, float) else
                                ("closed" if str(v).startswith("Closed") else
                                 "open" if str(v).startswith("Open") else str(v)))
                parts.append(",".join(vals))
            parts.append("```")
        if self.pull_result:
            pcols = [c for c in FAST_POLL if any(c in r for r in self.pull_result)]
            parts += ["", "## Full-throttle test readings", "", "```csv", ",".join(pcols)]
            parts += [",".join(f"{r[c]:.4g}" if isinstance(r.get(c), float) else ""
                               for c in pcols) for r in self.pull_result]
            parts.append("```")
        if data_note:
            parts += ["", data_note]
        try:
            tail = DEBUG_LOG.read_text(errors="replace").splitlines()[-80:]
        except OSError:
            tail = []
        if tail:
            parts += ["", "## Adapter log (last lines, for connection problems)", "", "```",
                      *tail, "```"]
        return "\n".join(parts) + "\n"

    def _share_with_claude(self, notes):
        text = self._analysis_bundle(notes)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"for-claude-{datetime.now():%Y%m%d-%H%M%S}.md"
        path.write_text(text, encoding="utf-8")
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()  # make sure the clipboard is set before the browser opens
        webbrowser.open("https://claude.ai/new")
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", str(path)], check=False)  # show it in Finder too
        self.status.set(f"Copied for Claude ({len(text) // 1000} KB). Paste it into the new "
                        f"chat with {PASTE_KEYS}. Also saved to {path}")

    def _quit(self):
        if self.log_file:
            self.log_file.close()
        if self.car:
            try:
                self.car.close()
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
