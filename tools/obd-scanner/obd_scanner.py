#!/usr/bin/env python3
"""OBD Scanner: read and clear trouble codes, watch live engine data and get
repair tips, through an ELM327 Bluetooth/USB adapter. Needs: pip3 install obd"""

import csv
import glob
import math
import queue
import random
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import diagnosis

DEMO_PORT = "Demo (no car)"
LOG_DIR = Path.home() / "Documents" / "OBD Scanner"
HISTORY_LEN = 600  # about 10 minutes of readings

PROTOCOLS = {
    "Auto-detect": None,
    "CAN 11-bit 500k (SX4)": "6",
    "CAN 29-bit 500k": "7",
    "CAN 11-bit 250k": "8",
    "CAN 29-bit 250k": "9",
}

# (python-OBD command name, label shown in the app)
LIVE = [
    ("RPM", "Engine speed"),
    ("SHORT_FUEL_TRIM_1", "Short-term fuel trim"),
    ("LONG_FUEL_TRIM_1", "Long-term fuel trim"),
    ("COOLANT_TEMP", "Coolant temperature"),
    ("MAF", "Mass air flow"),
    ("O2_B1S1", "O2 sensor (upstream)"),
    ("O2_B1S2", "O2 sensor (downstream)"),
    ("TIMING_ADVANCE", "Timing advance"),
    ("ENGINE_LOAD", "Engine load"),
    ("INTAKE_TEMP", "Intake air temperature"),
    ("THROTTLE_POS", "Throttle position"),
    ("CONTROL_MODULE_VOLTAGE", "Battery / charging voltage"),
    ("FUEL_STATUS", "Fuel system"),
    ("RUN_TIME", "Time since start"),
]
TRIMS = {"SHORT_FUEL_TRIM_1", "LONG_FUEL_TRIM_1"}
TRIM_LIMIT = 10.0  # percent; beyond this the row is highlighted
CYLINDERS = 4

LEVEL_STYLE = {  # icon, colour
    diagnosis.PROBLEM: ("●", "#c0392b"),
    diagnosis.CHECK: ("●", "#d68910"),
    diagnosis.INFO: ("●", "#2471a3"),
    diagnosis.OK: ("●", "#1e8449"),
}


def list_ports():
    ports = [p for p in sorted(glob.glob("/dev/cu.*")) if "Bluetooth-Incoming" not in p]
    return ports + [DEMO_PORT]


def short_fuel_status(value):
    s = value[0] if isinstance(value, tuple) else str(value)
    if s.startswith("Closed loop, using at least"):
        return "Closed loop (fault)"
    if s.startswith("Closed loop"):
        return "Closed loop"
    if "temperature" in s:
        return "Open loop (cold)"
    if "load" in s:
        return "Open loop (load/decel)"
    if "failure" in s:
        return "Open loop (fault)"
    return s or "–"


class RealCar:
    def __init__(self, port, protocol):
        import obd

        obd.logger.setLevel("ERROR")
        self.obd = obd
        self.c = obd.OBD(port, protocol=protocol, fast=False)
        if not self.c.is_connected():
            status = self.c.status()
            self.c.close()
            if status == obd.OBDStatus.NOT_CONNECTED:
                raise RuntimeError("No reply from the adapter. Is it paired and plugged in?")
            raise RuntimeError("Adapter found, but the car did not answer. "
                               "Turn the ignition on, or try another protocol.")
        self.name = f"{port} · {self.c.protocol_name()}"
        self.cmds = [(n, obd.commands[n]) for n, _ in LIVE if self.c.supports(obd.commands[n])]

    def codes(self):
        out = []
        for kind, cmd in (("Stored", self.obd.commands.GET_DTC),
                          ("Pending", self.obd.commands.GET_CURRENT_DTC)):
            r = self.c.query(cmd, force=True)
            for code, desc in (r.value or []):
                out.append((code, kind, desc or "Manufacturer-specific code"))
        return out, self.misfires()

    def misfires(self):
        """Per-cylinder misfire counts from Mode 06, or None if the car doesn't report them."""
        counts = {}
        for cyl in range(1, CYLINDERS + 1):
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
        self.c.query(self.obd.commands.CLEAR_DTC, force=True)

    def live(self):
        data = {}
        for name, cmd in self.cmds:
            v = self.c.query(cmd).value
            if v is None:
                continue
            if name == "FUEL_STATUS":
                data[name] = short_fuel_status(v), (v[0] if isinstance(v, tuple) else str(v))
            elif hasattr(v, "magnitude"):
                num = float(v.magnitude)
                data[name] = (format_value(name, num, f"{v.units:~}"), num)
            else:
                data[name] = (str(v), None)
        return data

    def close(self):
        self.c.close()


def format_value(name, num, unit):
    if name == "RUN_TIME":
        return f"{int(num) // 60}:{int(num) % 60:02d}"
    if name == "RPM":
        return f"{num:.0f} rpm"
    if name.startswith("O2_") or name == "CONTROL_MODULE_VOLTAGE":
        return f"{num:.2f} V"
    return f"{num:.1f} {unit}".strip()


class DemoCar:
    """Simulates a warm engine with a small vacuum leak and a weak cylinder 2.
    It idles for 40 s, then holds 2500 rpm for 20 s, and repeats."""
    name = "Demo data"

    def __init__(self):
        self.t0 = time.time()
        self._codes = [("P0171", "Stored", "System Too Lean (Bank 1)"),
                       ("P0302", "Pending", "Cylinder 2 Misfire Detected")]

    def codes(self):
        return list(self._codes), {1: 0, 2: 37, 3: 2, 4: 1}

    def clear(self):
        self._codes = []

    def live(self):
        g = random.gauss
        t = time.time() - self.t0
        revving = (t % 60) > 40
        rpm = g(2500, 30) if revving else g(735, 12)
        trim_s = g(-2, 1.5) if revving else g(6, 1.5)
        o2 = 0.45 + 0.4 * math.sin(t * 2.3) + g(0, 0.03)
        vals = {
            "RPM": rpm, "SHORT_FUEL_TRIM_1": trim_s, "LONG_FUEL_TRIM_1": g(6, 0.2),
            "COOLANT_TEMP": g(90, 0.3), "MAF": g(9.5, 0.3) if revving else g(2.6, 0.1),
            "O2_B1S1": max(0.05, min(0.9, o2)), "O2_B1S2": g(0.65, 0.02),
            "TIMING_ADVANCE": g(28, 1) if revving else g(8, 4.5),
            "ENGINE_LOAD": g(22, 1) if revving else g(25, 1), "INTAKE_TEMP": g(31, 0.2),
            "THROTTLE_POS": g(18, 0.3) if revving else g(13, 0.1),
            "CONTROL_MODULE_VOLTAGE": g(14.1, 0.05), "RUN_TIME": 900 + t,
        }
        units = {"SHORT_FUEL_TRIM_1": "%", "LONG_FUEL_TRIM_1": "%", "COOLANT_TEMP": "°C",
                 "MAF": "g/s", "TIMING_ADVANCE": "°", "ENGINE_LOAD": "%",
                 "INTAKE_TEMP": "°C", "THROTTLE_POS": "%"}
        data = {k: (format_value(k, v, units.get(k, "")), v) for k, v in vals.items()}
        data["FUEL_STATUS"] = ("Closed loop", "Closed loop, using oxygen sensor feedback")
        return data

    def close(self):
        pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("OBD Scanner")
        self.geometry("1040x760")
        self.minsize(860, 620)

        self.car = None
        self.live_on = False
        self.log_file = None
        self.log_writer = None
        self.codes_data = []
        self.misfires = None
        self.history = []
        self.last_diag = 0.0
        self.jobs = queue.Queue()
        self.results = queue.Queue()

        self._build()
        self._set_connected(False)
        self._render_findings([diagnosis.Finding(
            diagnosis.INFO, "Not connected",
            "Plug the adapter in, turn the ignition on, pick the adapter above and press "
            "Connect. Choose “Demo (no car)” to try the app without the car.",
            ["For the most useful check: warm the engine fully, let it idle 2 minutes, "
             "hold 2500 rpm for 30 seconds, then idle again."])])
        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._drain)
        self.protocol("WM_DELETE_WINDOW", self._quit)

    # ---------- layout ----------
    def _build(self):
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Adapter").pack(side="left")
        self.port = ttk.Combobox(top, state="readonly", width=28)
        self.port.pack(side="left", padx=(6, 2))
        ttk.Button(top, text="↻", width=3, command=self._refresh_ports).pack(side="left")
        self.proto = ttk.Combobox(top, state="readonly", width=22, values=list(PROTOCOLS))
        self.proto.current(1)
        self.proto.pack(side="left", padx=10)
        self.connect_btn = ttk.Button(top, text="Connect", command=self._toggle_connect)
        self.connect_btn.pack(side="left")
        self.report_btn = ttk.Button(top, text="Save report", command=self._save_report)
        self.report_btn.pack(side="right")
        self._refresh_ports()

        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True, padx=10)

        upper = ttk.Frame(panes)
        upper.columnconfigure(0, weight=3)
        upper.columnconfigure(1, weight=2)
        upper.rowconfigure(0, weight=1)
        panes.add(upper, weight=1)

        left = ttk.LabelFrame(upper, text="Trouble codes", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.codes = ttk.Treeview(left, columns=("code", "kind", "desc"), show="headings",
                                  height=6)
        for col, text, width in (("code", "Code", 70), ("kind", "Type", 70),
                                 ("desc", "Description", 260)):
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
        self.live = ttk.Treeview(right, columns=("name", "value"), show="headings", height=14)
        self.live.heading("name", text="Reading")
        self.live.heading("value", text="Value")
        self.live.column("name", width=180)
        self.live.column("value", width=140, anchor="e")
        self.live.tag_configure("warn", foreground="#c0392b")
        for name, label in LIVE:
            self.live.insert("", "end", iid=name, values=(label, "–"))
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

        lower = ttk.LabelFrame(panes, text="Diagnosis and repair tips", padding=8)
        panes.add(lower, weight=1)
        self.tips = tk.Text(lower, wrap="word", height=12, relief="flat", padx=8, pady=6,
                            background="#fbfbfb", foreground="#1c1c1c",
                            highlightthickness=0, cursor="arrow")
        sb = ttk.Scrollbar(lower, command=self.tips.yview)
        self.tips.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tips.pack(fill="both", expand=True)
        base = ("Helvetica", 13)
        self.tips.tag_configure("title", font=(base[0], base[1], "bold"), spacing1=8)
        self.tips.tag_configure("why", font=base, foreground="#555555", lmargin1=22, lmargin2=22)
        self.tips.tag_configure("tip", font=base, lmargin1=22, lmargin2=36, spacing1=2)
        for level, (_, colour) in LEVEL_STYLE.items():
            self.tips.tag_configure(level, foreground=colour, font=(base[0], base[1] + 2))
        self.tips.tag_configure("note", font=(base[0], base[1] - 2), foreground="#777777",
                                spacing1=12)
        self.tips.configure(state="disabled")

        self.status = tk.StringVar(value="Not connected")
        ttk.Label(self, textvariable=self.status, padding=10, anchor="w").pack(fill="x")

    def _refresh_ports(self):
        ports = list_ports()
        self.port["values"] = ports
        if self.port.get() not in ports:
            self.port.current(0)

    def _set_connected(self, on):
        state = "normal" if on else "disabled"
        for w in (self.read_btn, self.clear_btn, self.live_chk, self.log_chk):
            w.config(state=state)
        self.connect_btn.config(text="Disconnect" if on else "Connect", state="normal")
        self.port.config(state="disabled" if on else "readonly")
        self.proto.config(state="disabled" if on else "readonly")

    # ---------- findings ----------
    def _render_findings(self, findings):
        y = self.tips.yview()[0]
        self.tips.configure(state="normal")
        self.tips.delete("1.0", "end")
        for f in findings:
            icon, _ = LEVEL_STYLE[f.level]
            self.tips.insert("end", icon + " ", f.level)
            self.tips.insert("end", f.title + "\n", "title")
            if f.why:
                self.tips.insert("end", f.why + "\n", "why")
            for t in f.tips:
                self.tips.insert("end", "– " + t + "\n", "tip")
        self.tips.insert("end", "Tips are guidance based on typical values, not a definitive "
                                "diagnosis. Generic OBD data can't see ABS, airbag or other "
                                "Suzuki-specific modules, or mechanical parts like mounts.",
                         "note")
        self.tips.configure(state="disabled")
        self.tips.yview_moveto(y)

    def _update_findings(self, force=False):
        if not force and time.time() - self.last_diag < 2:
            return
        self.last_diag = time.time()
        self._render_findings(diagnosis.diagnose(self.codes_data, self.history, self.misfires))

    # ---------- background worker ----------
    # All adapter traffic happens on this one thread; the UI only reads results.
    def _run(self, fn, done):
        self.jobs.put((fn, done))

    def _worker(self):
        while True:
            try:
                fn, done = self.jobs.get(timeout=0.3)
            except queue.Empty:
                car = self.car
                if not (self.live_on and car):
                    continue
                fn, done = car.live, self._show_live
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
        self.after(100, self._drain)

    def _error(self, err):
        self.status.set(f"Error: {err}")
        if self.car is None:
            self._set_connected(False)
        elif self.live_on:  # stop polling so the same error does not repeat
            self.live_var.set(False)
            self._toggle_live()

    # ---------- actions ----------
    def _toggle_connect(self):
        if self.car:
            self.live_var.set(False)
            self.log_var.set(False)
            self._toggle_live()
            self._toggle_log()
            car, self.car = self.car, None
            self._run(car.close, lambda _: None)
            self._set_connected(False)
            self.status.set("Not connected")
            return
        port, protocol = self.port.get(), PROTOCOLS[self.proto.get()]
        self.connect_btn.config(state="disabled")
        self.status.set(f"Connecting to {port}… (can take 10–20 s)")
        self._run(lambda: DemoCar() if port == DEMO_PORT else RealCar(port, protocol),
                  self._connected)

    def _connected(self, car):
        self.car = car
        self.history = []
        self._set_connected(True)
        self.status.set(f"Connected: {car.name}")
        self._read_codes()
        self.live_var.set(True)
        self._toggle_live()

    def _read_codes(self):
        self.status.set("Reading codes…")
        self._run(self.car.codes, self._show_codes)

    def _show_codes(self, result):
        codes, misfires = result
        self.codes_data, self.misfires = codes, misfires
        self.codes.delete(*self.codes.get_children())
        for row in codes:
            self.codes.insert("", "end", values=row)
        if misfires is None:
            self.misfire_lbl.config(text="Misfire counts: not reported by this car")
        else:
            self.misfire_lbl.config(text="Misfire counts: " + "   ".join(
                f"cyl {c}: {n}" for c, n in misfires.items()))
        self.status.set(f"{len(codes)} code(s) found" if codes else "No trouble codes")
        self._update_findings(force=True)

    def _clear_codes(self):
        if not messagebox.askyesno(
                "Clear trouble codes?",
                "This erases stored codes and freeze-frame data and resets the "
                "emissions readiness monitors.\n\nDo it with the ignition on and the "
                "engine off. A real fault will come back.", icon="warning"):
            return
        self.status.set("Clearing codes…")
        self._run(self.car.clear, lambda _: self._read_codes())

    def _toggle_live(self):
        self.live_on = self.live_var.get()

    def _show_live(self, data):
        if not self.live_on:
            return
        for name, _ in LIVE:
            text, num = data.get(name, ("n/a", None))
            warn = name in TRIMS and isinstance(num, float) and abs(num) > TRIM_LIMIT
            self.live.set(name, "value", text)
            self.live.item(name, tags=("warn",) if warn else ())
        self.history.append({k: v[1] for k, v in data.items() if v[1] is not None})
        del self.history[:-HISTORY_LEN]
        if self.log_writer:
            self.log_writer.writerow([datetime.now().isoformat(timespec="seconds")]
                                     + [data.get(n, ("", None))[0] for n, _ in LIVE])
            self.log_file.flush()
        self._update_findings()

    def _toggle_log(self):
        if self.log_var.get():
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            path = LOG_DIR / f"obd-{datetime.now():%Y%m%d-%H%M%S}.csv"
            self.log_file = open(path, "w", newline="")
            self.log_writer = csv.writer(self.log_file)
            self.log_writer.writerow(["time"] + [n for n, _ in LIVE])
            self.live_var.set(True)
            self._toggle_live()
            self.status.set(f"Recording to {path}")
        elif self.log_file:
            self.log_file.close()
            self.log_file = self.log_writer = None

    def _save_report(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"report-{datetime.now():%Y%m%d-%H%M%S}.txt"
        path.write_text(diagnosis.report(self.codes_data, self.history, self.misfires))
        self.status.set(f"Report saved to {path}")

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
