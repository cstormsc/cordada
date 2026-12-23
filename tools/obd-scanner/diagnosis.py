"""Turns trouble codes and a history of live readings into findings with repair tips.

Pure logic, no adapter or UI code, so it can be tested on its own.
Thresholds are typical values for a petrol engine like the Suzuki SX4's
1.6 (M16A) or 2.0 (J20A); they are guidance, not a verdict. Pass engine (a spec
from performance.ENGINES) to scale them to another car, or to skip petrol-only
checks on a diesel.
"""

from dataclasses import dataclass, field
from statistics import mean, pstdev

# Severity order: problem > check > info > ok
HEALTHY_TITLE = "Data looks healthy: if it still shakes, suspect mounts"
PROBLEM, CHECK, INFO, OK = "problem", "check", "info", "ok"
ORDER = {PROBLEM: 0, CHECK: 1, INFO: 2, OK: 3}


@dataclass
class Finding:
    level: str
    title: str
    why: str
    tips: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Trouble-code tips (most common codes on small 4-cylinder petrol engines)
# ---------------------------------------------------------------------------
CODE_TIPS = {
    "P0171": ("Mixture too lean", [
        "Look for vacuum leaks: intake hoses, PCV hose, brake booster hose, intake gasket.",
        "After injector work, check the injector O-rings and that the fuel rail is fully seated.",
        "Check the fuel hose you replaced for leaks and correct clamping.",
        "Clean the mass air flow sensor with MAF cleaner (never touch the wire).",
        "If trims stay high at 2500 rpm too, test fuel pressure (pump, filter, regulator).",
    ]),
    "P0172": ("Mixture too rich", [
        "Check for a leaking or stuck-open injector (fuel smell, black plugs).",
        "Check the air filter is not blocked.",
        "A contaminated MAF or a failing upstream O2 sensor can also cause it.",
    ]),
    "P0300": ("Random misfire", [
        "Usually a shared cause: vacuum leak, low fuel pressure, or poor fuel.",
        "Check fuel trims: if they are high positive, fix the lean condition first.",
        "Inspect plugs and coils for cracks or oil in the plug wells (valve cover gasket).",
    ]),
    "P0101": ("Air flow sensor reading out of range", [
        "Clean the MAF sensor and check for leaks between the MAF and throttle body.",
        "Check the air filter and its housing clips.",
    ]),
    "P0102": ("Air flow sensor signal low", [
        "Check the MAF connector and wiring; clean the sensor.",
    ]),
    "P0113": ("Intake air temperature sensor high (open circuit)", [
        "Check the sensor connector; on many Suzukis it is built into the MAF.",
    ]),
    "P0117": ("Coolant temperature sensor low", ["Check the sensor and its wiring for a short."]),
    "P0118": ("Coolant temperature sensor high", ["Check the sensor connector and wiring for an open circuit."]),
    "P0128": ("Engine takes too long to warm up", [
        "Thermostat stuck open: replace it (cheap and common).",
        "After a radiator job, make sure the system is bled of air.",
    ]),
    "P0130": ("Upstream O2 sensor circuit", ["Check the sensor wiring and connector; replace the sensor if old."]),
    "P0131": ("Upstream O2 sensor low voltage", ["Check for exhaust leaks before the sensor, then the sensor itself."]),
    "P0133": ("Upstream O2 sensor slow response", ["The sensor is ageing; replace the upstream O2 sensor."]),
    "P0134": ("Upstream O2 sensor no activity", ["Check the heater fuse, wiring, then the sensor."]),
    "P0135": ("Upstream O2 sensor heater", ["Check the O2 heater fuse and wiring; usually the sensor needs replacing."]),
    "P0141": ("Downstream O2 sensor heater", ["Check the fuse and wiring; usually the sensor needs replacing."]),
    "P0325": ("Knock sensor circuit", ["Check the knock sensor connector and wiring; a faulty one can retard timing."]),
    "P0335": ("Crankshaft position sensor", [
        "Can cause stalling or no-start. Check the sensor, its connector, and the reluctor gap.",
    ]),
    "P0340": ("Camshaft position sensor", ["Check the sensor and connector; also confirm timing chain is not stretched."]),
    "P0011": ("Camshaft timing over-advanced", [
        "Check the engine oil level and condition first (variable valve timing uses oil pressure).",
        "Then check the oil control valve and its screen filter.",
    ]),
    "P0010": ("Camshaft timing actuator circuit", ["Check the oil control valve connector and solenoid."]),
    "P0400": ("EGR flow", ["Clean the EGR valve and passages of carbon."]),
    "P0401": ("EGR flow too low", ["Clean the EGR valve and passages of carbon."]),
    "P0420": ("Catalytic converter efficiency low", [
        "Fix any misfire or mixture problem first; they damage the converter.",
        "Check for exhaust leaks and the downstream O2 sensor before replacing the converter.",
    ]),
    "P0442": ("Small evaporative (EVAP) leak", ["Check the fuel cap seal first, then EVAP hoses."]),
    "P0455": ("Large evaporative (EVAP) leak", ["Fuel cap loose or missing; then check the purge valve and hoses."]),
    "P0456": ("Very small EVAP leak", ["Replace the fuel cap seal; check EVAP hoses."]),
    "P0443": ("EVAP purge valve circuit", ["Check the purge valve connector; a stuck-open purge valve can make idle rough."]),
    "P0500": ("Vehicle speed sensor", ["Check the speed sensor on the gearbox and its wiring."]),
    "P0505": ("Idle air control", [
        "Clean the throttle body and idle air passage; carbon here causes uneven idle.",
    ]),
    "P0506": ("Idle speed lower than expected", ["Clean the throttle body; check for heavy load from the alternator or A/C."]),
    "P0507": ("Idle speed higher than expected", ["Look for a vacuum leak; clean the throttle body."]),
    "P0562": ("System voltage low", ["Test the battery and alternator output (should be 13.5–14.7 V running)."]),
}

# ---- Transmission codes (automatic gearboxes) ----
ATF = ("First check the automatic transmission fluid: level (warm engine, running, on level "
       "ground, per the owner's manual) and condition. Dark, burnt-smelling or low fluid "
       "causes most gearbox codes.")
TRANS_GENERIC = [ATF, "If the fluid is fine, the gearbox needs a scanner that reads its own "
                      "module (Suzuki SDT, Autel, Launch) or an automatic-gearbox specialist."]
CODE_TIPS.update({
    "P0700": ("The transmission module reported a fault", [
        "The gearbox computer stored its own code: look for a code from the Transmission "
        "module in the list.",
        "If there isn't one, it's a maker-specific gearbox code: it needs a scanner that reads "
        "the transmission module (Suzuki SDT, Autel, Launch).", ATF]),
    "P0705": ("Gear selector (range) sensor circuit", [
        "Check the range sensor on the side of the gearbox, where the shift cable attaches, "
        "and its connector.",
        "A stretched or misadjusted shift cable sets this code; signs are no start in P or N, "
        "or the wrong gear on the dashboard."]),
    "P0706": ("Gear selector (range) sensor out of range", [
        "Adjust the range sensor and shift cable; check the connector for corrosion."]),
    "P0710": ("Gearbox fluid temperature sensor circuit", [
        "Check the sensor connector and wiring at the gearbox.", ATF]),
    "P0711": ("Gearbox fluid temperature sensor range", [
        "Can be real overheating: check the fluid level and the gearbox cooler lines "
        "(they run to the radiator, so check them after your radiator job).", ATF]),
    "P0712": ("Gearbox fluid temperature sensor low", [
        "Usually a short in the sensor or wiring; check the connector at the gearbox."]),
    "P0713": ("Gearbox fluid temperature sensor high", [
        "Usually an open circuit: check the connector at the gearbox and the wiring."]),
    "P0715": ("Input (turbine) speed sensor", [
        "Check the sensor connector and wiring; remove the sensor and clean metal debris "
        "off its tip.", "Causes harsh or erratic shifting until it's fixed."]),
    "P0720": ("Output speed sensor", [
        "Check the sensor connector and wiring; clean its tip.",
        "The speedometer may also jump or drop to zero."]),
    "P0725": ("Engine speed signal to the gearbox", [
        "Check the crankshaft sensor signal and wiring; look for an engine code alongside."]),
    "P0730": ("Gearbox slipping (wrong gear ratio)", [
        ATF, "If the fluid is fine: a shift solenoid or worn internal clutches; needs an "
             "automatic-gearbox specialist."]),
    "P0740": ("Torque converter lock-up circuit", [
        "Check the gearbox wiring harness and connector to the solenoids."]),
    "P0741": ("Torque converter lock-up not engaging", [
        "A classic cause of a shudder at 60–90 km/h on light throttle, like driving over "
        "rumble strips.",
        "Change the fluid first (drain and fill with the correct type): old fluid is the most "
        "common cause.",
        "If it persists: the lock-up solenoid, then the torque converter itself."]),
    "P0742": ("Torque converter lock-up stuck on", [
        "The engine may stall or nearly stall when stopping.",
        "Usually the lock-up solenoid or a sticking valve; fresh fluid sometimes frees it."]),
    "P0743": ("Torque converter lock-up solenoid electrical", [
        "Check the gearbox connector and wiring; the solenoid may need replacing."]),
    "P0744": ("Torque converter lock-up intermittent", [
        "Check for a loose connector or chafed wiring at the gearbox.", ATF]),
    "P0780": ("Shift malfunction", [ATF, "Then the shift solenoids (most gearboxes have a "
                                         "replaceable solenoid pack)."]),
    "P0850": ("Park/neutral switch input", [
        "Check the range sensor and shift cable adjustment."]),
    "P0894": ("Gearbox component slipping", TRANS_GENERIC),
})
for _gear in range(1, 7):
    CODE_TIPS[f"P073{_gear}"] = (f"Gearbox slipping in gear {_gear}", TRANS_GENERIC)
for _n, _letter in enumerate("ABCDE"):
    CODE_TIPS[f"P07{50 + 5 * _n}"] = (f"Shift solenoid {_letter} electrical", [
        "Check the gearbox connector and wiring; the solenoid may need replacing.", ATF])
    CODE_TIPS[f"P07{51 + 5 * _n}"] = (f"Shift solenoid {_letter} stuck or not working", [
        ATF, "Fresh fluid can free a sticking solenoid; otherwise replace the solenoid."])
for _code in ("P0716", "P0717", "P0721", "P0722"):
    CODE_TIPS[_code] = CODE_TIPS[_code[:4] + ("5" if _code[3] == "1" else "0")]
for _cyl in range(1, 13):
    CODE_TIPS[f"P03{_cyl:02d}"] = (f"Misfire in cylinder {_cyl}", [
        f"Swap the cylinder {_cyl} coil with a neighbouring one, clear codes, and drive: "
        "if the misfire moves, replace the coil.",
        "If it stays, swap the spark plug; check it for cracks or fouling.",
        f"If it still stays on cylinder {_cyl}: injector (swap test) or a compression test.",
        "Since you cleaned the injectors, check that this injector's connector and O-ring are seated.",
    ])
for _cyl in range(1, 13):
    CODE_TIPS[f"P02{_cyl:02d}"] = (f"Injector circuit, cylinder {_cyl}", [
        "Check the injector connector (easy to leave loose after injector work) and wiring.",
    ])
    CODE_TIPS[f"P03{50 + _cyl}"] = (f"Ignition coil circuit, cylinder {_cyl}", [
        "Check the coil connector and wiring; swap coils to confirm.",
    ])

PREFIX_TIPS = {
    "P": "Engine or transmission code.",
    "C": "Chassis code (often ABS); needs a scanner that reads that module for detail.",
    "B": "Body code (airbags, lights, comfort); needs a manufacturer-level scanner.",
    "U": "Network communication code between modules; check wiring and battery health.",
}


def is_transmission(code, module=""):
    return module == "Transmission" or code[:3] in ("P07", "P08", "P09")


def code_findings(codes):
    """codes: list of (code, kind, description[, module]), or None if not read."""
    out = []
    if codes is None:
        return [Finding(INFO, "Trouble codes not read yet",
                        "The car hasn't answered the trouble-code request, so there may or may "
                        "not be codes.", ["Press Read codes to try again."])]
    for code, kind, desc, *module in codes:
        module = module[0] if module else ""
        title, tips = CODE_TIPS.get(code, (desc, []))
        if not tips:
            if is_transmission(code, module) and code[1] == "0":
                tips = list(TRANS_GENERIC)
            elif len(code) > 1 and code[1] in "123":
                tips = ["Manufacturer-specific code: look it up by number for your car's make."]
                if is_transmission(code, module):
                    tips += TRANS_GENERIC[:1]
            else:
                tips = [PREFIX_TIPS.get(code[:1], "Look this code up by number.")]
        level = PROBLEM if kind == "Stored" else CHECK
        source = f" from the {module.lower()} module" if module else ""
        why = f"{kind} code {code}{source}" + (
            "" if kind == "Stored" else " (seen once, not yet confirmed; no warning light yet)")
        out.append(Finding(level, f"{code}: {title}", why, tips))
    return out


# ---------------------------------------------------------------------------
# Live-data rules
# ---------------------------------------------------------------------------
def _vals(history, key, rows=None):
    rows = history if rows is None else rows
    return [r[key] for r in rows if isinstance(r.get(key), (int, float))]


def _avg(history, key, rows=None):
    v = _vals(history, key, rows)
    return mean(v) if v else None


def live_findings(history, misfires=None, engine=None):
    """history: list of dicts {pid name: float or str}, oldest first, about 1 per second.
    misfires: optional {cylinder: count} from the Mode 06 misfire monitor.
    engine: optional spec dict (litres, fuel) to scale the air-flow checks."""
    engine = engine or {}
    diesel = engine.get("fuel") == "diesel"
    litres = engine.get("litres", 1.6)
    out = []
    if misfires:
        out += _misfire_findings(misfires)
    if len(history) < 10:
        out.append(Finding(INFO, "Collecting live data…",
                           "Need about 10 seconds of readings before judging anything."))
        return out

    recent = history[-60:]
    coolant = _avg(history, "COOLANT_TEMP", recent)
    run_time = _vals(history, "RUN_TIME", recent)
    run_time = run_time[-1] if run_time else None

    # --- Battery / charging -------------------------------------------------
    volts = _avg(history, "CONTROL_MODULE_VOLTAGE", recent)
    rpm_now = _avg(history, "RPM", recent[-5:])
    if volts is not None and rpm_now and rpm_now > 400:
        if volts < 13.0:
            out.append(Finding(PROBLEM, f"Charging voltage low ({volts:.1f} V)",
                               "With the engine running it should be 13.5–14.7 V.",
                               ["Test the alternator and its belt; check battery terminals.",
                                "Low voltage weakens the coils and can make idle rough."]))
        elif volts > 15.0:
            out.append(Finding(PROBLEM, f"Charging voltage high ({volts:.1f} V)",
                               "Above 15 V the regulator is overcharging.",
                               ["Have the alternator regulator checked."]))

    # --- Temperature --------------------------------------------------------
    if coolant is not None:
        if coolant > 105:
            out.append(Finding(PROBLEM, f"Engine running hot ({coolant:.0f} °C)",
                               "Normal is 85–95 °C. Stop and let it cool if it keeps rising.",
                               ["After a radiator replacement, trapped air is the usual cause: "
                                "bleed the cooling system with the heater on full.",
                                "Check the radiator fan switches on around 95–100 °C.",
                                "Check coolant level (cold) and for leaks at the new hoses."]))
        elif coolant < 75 and run_time and run_time > 600:
            out.append(Finding(CHECK, f"Engine not warming up ({coolant:.0f} °C after "
                                      f"{run_time / 60:.0f} min)",
                               "Should reach 85–95 °C within about 10 minutes.",
                               ["Thermostat stuck open: replace it.",
                                "A cold engine runs richer and less smoothly."]))
        elif coolant < 75:
            out.append(Finding(INFO, f"Engine still warming up ({coolant:.0f} °C)",
                               "Fuel trim and idle checks are only reliable above about 80 °C.",
                               ["Let it idle until the temperature settles."]))

    warm = coolant is not None and coolant >= 80

    # --- Open/closed loop ---------------------------------------------------
    loop = [r.get("FUEL_STATUS") for r in recent if isinstance(r.get("FUEL_STATUS"), str)]
    if warm and loop and all("fault" in s.lower() or "system failure" in s.lower() for s in loop[-5:]):
        out.append(Finding(PROBLEM, "Fuel control has a fault",
                           f"The ECU reports: {loop[-1]}.",
                           ["Usually an O2 sensor problem; check codes and the O2 reading."]))

    # Split readings into warm idle and around 2500 rpm
    idle = [r for r in history if _num(r, "RPM") and r["RPM"] < 1100
            and _num(r, "COOLANT_TEMP") and r["COOLANT_TEMP"] >= 80]
    cruise = [r for r in history if _num(r, "RPM") and 2200 <= r["RPM"] <= 3000
              and _num(r, "COOLANT_TEMP") and r["COOLANT_TEMP"] >= 80]

    # --- Fuel trims ---------------------------------------------------------
    def total_trim(rows):
        s, l = _avg(history, "SHORT_FUEL_TRIM_1", rows), _avg(history, "LONG_FUEL_TRIM_1", rows)
        if s is None or l is None:
            return None
        return s + l

    t_idle = total_trim(idle[-60:]) if len(idle) >= 10 else None
    t_cruise = total_trim(cruise[-30:]) if len(cruise) >= 8 else None
    trims_bad = False

    if t_idle is not None:
        if t_idle > 10:
            trims_bad = True
            if t_cruise is not None and t_cruise < t_idle - 6:
                out.append(Finding(PROBLEM, f"Vacuum leak likely (trims +{t_idle:.0f}% at idle, "
                                            f"{t_cruise:+.0f}% at 2500 rpm)",
                                   "The engine is lean at idle and the extra fuel is no longer "
                                   "needed at higher revs: classic unmetered air.",
                                   ["Spray carb cleaner or use a smoke test around the intake; "
                                    "idle changes when you hit the leak.",
                                    "Check injector O-rings and intake hoses disturbed by your "
                                    "injector and fuel rail work.",
                                    "Check PCV valve hose and brake booster hose."]))
            elif t_cruise is not None:
                out.append(Finding(PROBLEM, f"Lean at all speeds (trims +{t_idle:.0f}% idle, "
                                            f"+{t_cruise:.0f}% at 2500 rpm)",
                                   "Lean everywhere points at fuel delivery or air metering "
                                   "rather than a vacuum leak.",
                                   ["Test fuel pressure; check the fuel filter and pump.",
                                    "Inspect the fuel hose you replaced for seepage.",
                                    "Clean the MAF sensor."]))
            else:
                out.append(Finding(PROBLEM, f"Running lean at idle (trims +{t_idle:.0f}%)",
                                   "Normal is within about ±8%. The ECU is adding fuel to "
                                   "compensate for extra air or too little fuel.",
                                   ["Hold 2500 rpm for 30 seconds: the app will then tell a "
                                    "vacuum leak apart from a fuel delivery problem.",
                                    "Check injector O-rings and intake hoses first."]))
        elif t_idle < -10:
            trims_bad = True
            out.append(Finding(PROBLEM, f"Running rich at idle (trims {t_idle:.0f}%)",
                               "The ECU is taking fuel away: too much fuel is getting in.",
                               ["Check for a leaking injector (common after cleaning if a "
                                "seal was damaged) or high fuel pressure.",
                                "Check the EVAP purge valve is not stuck open.",
                                "A dirty air filter or failing O2 sensor can also cause it."]))
        else:
            out.append(Finding(OK, f"Fuel trims normal at idle ({t_idle:+.0f}%)",
                               "No sign of a vacuum leak or fuel delivery problem."))
    elif warm and _vals(history, "LONG_FUEL_TRIM_1", recent):
        out.append(Finding(INFO, "Waiting for steady warm idle",
                           "Let the engine idle (below 1100 rpm) for a minute to judge fuel trims."))

    if t_cruise is None and t_idle is not None and abs(t_idle) > 10:
        pass  # tip already asks for the 2500 rpm test
    elif t_cruise is None and t_idle is not None:
        out.append(Finding(INFO, "Optional: hold 2500 rpm for 30 seconds",
                           "Comparing trims at idle and 2500 rpm separates a vacuum leak "
                           "from a fuel delivery problem."))

    # --- Idle quality -------------------------------------------------------
    idle_recent = idle[-30:]
    rough = False
    if len(idle_recent) >= 15:
        rpms = _vals(history, "RPM", idle_recent)
        avg_rpm, sd_rpm = mean(rpms), pstdev(rpms)
        if sd_rpm > 35:
            rough = True
            out.append(Finding(PROBLEM, f"Idle speed unsteady (±{sd_rpm:.0f} rpm)",
                               "A smooth idle varies by less than about 25 rpm.",
                               ["With no misfire codes, clean the throttle body and idle air "
                                "passage.",
                                "Check for vacuum leaks and the condition of plugs and coils."]))
        if avg_rpm > 950:
            out.append(Finding(CHECK, f"Idle speed high ({avg_rpm:.0f} rpm warm)",
                               "Warm idle is normally about 650–850 rpm (higher with A/C on).",
                               ["Vacuum leak or a dirty or sticking idle control; clean the "
                                "throttle body."]))
        elif avg_rpm < 600:
            out.append(Finding(CHECK, f"Idle speed low ({avg_rpm:.0f} rpm)",
                               "A low idle makes the engine shake more on its mounts.",
                               ["Clean the throttle body and idle air passage.",
                                "Check for extra load: alternator, A/C compressor."]))

        timing = _vals(history, "TIMING_ADVANCE", idle_recent)
        if len(timing) >= 15 and pstdev(timing) > 4 and sd_rpm < 35:
            rough = True
            out.append(Finding(CHECK, f"Ignition timing hunting (±{pstdev(timing):.1f}°)",
                               "RPM looks steady but the ECU keeps moving the timing, which is "
                               "how it smooths out a weak cylinder.",
                               ["Check the misfire counts per cylinder (below) if available.",
                                "Swap coils and plugs between cylinders to find a weak one."]))

        load = _avg(history, "ENGINE_LOAD", idle_recent)
        if load is not None and load > 40 and not diesel:
            out.append(Finding(CHECK, f"High engine load at idle ({load:.0f}%)",
                               "Warm idle load is usually 15–35%.",
                               ["Turn off the A/C and lights and compare.",
                                "If still high, check the alternator, a dragging brake, or a "
                                "MAF reading too high."]))

        maf = _avg(history, "MAF", idle_recent)
        if maf is not None and t_idle is not None and not diesel:
            if maf < litres * 0.94 and t_idle > 10:
                out.append(Finding(CHECK, f"Air flow reading low ({maf:.1f} g/s at idle)",
                                   "Together with lean trims, the MAF may be under-reading.",
                                   ["Clean the MAF sensor; check for leaks after the sensor."]))
            elif maf > litres * 3.75:
                lo, hi = engine.get("idle_maf") or (2, 4)
                out.append(Finding(CHECK, f"Air flow reading high ({maf:.1f} g/s at idle)",
                                   f"Typical warm idle is {lo:g}–{hi:g} g/s for a "
                                   f"{litres:.1f} L engine.",
                                   ["Check for extra load, then the MAF sensor."]))

    # --- O2 sensor ----------------------------------------------------------
    o2 = _vals(history, "O2_B1S1", idle_recent if len(idle_recent) >= 20 else [])
    if len(o2) >= 20:
        if max(o2) < 0.3:
            out.append(Finding(PROBLEM, "Upstream O2 sensor stuck lean (below 0.3 V)",
                               "It should swing between about 0.1 and 0.9 V.",
                               ["Check for an exhaust leak before the sensor.",
                                "If fuel trims are normal, the sensor itself is likely failing."]))
        elif min(o2) > 0.6:
            out.append(Finding(PROBLEM, "Upstream O2 sensor stuck rich (above 0.6 V)",
                               "It should swing between about 0.1 and 0.9 V.",
                               ["Check for a leaking injector, or replace the sensor."]))

    # --- Overall ------------------------------------------------------------
    if warm and t_idle is not None and not trims_bad and not rough:
        out.append(Finding(INFO, HEALTHY_TITLE,
                           "Nothing in the engine data explains a vibration, so the cause is "
                           "probably mechanical, which the ECU cannot see.",
                           ["Compare the shake in Drive vs Neutral, and with the A/C on vs off: "
                            "if it changes, the engine or transmission mounts are worn.",
                            "Look for cracked rubber or a sagging engine; have someone rev the "
                            "engine lightly while you watch it rock.",
                            "Check nothing touches the body after the radiator job: radiator "
                            "supports, fan shroud, A/C lines, exhaust hangers."]))
    return out


def _misfire_findings(misfires):
    total = sum(misfires.values())
    if total == 0:
        return [Finding(OK, "No misfires counted on any cylinder",
                        "Read from the ECU's misfire monitor for the current/last drive.")]
    worst = max(misfires, key=misfires.get)
    counts = ", ".join(f"cyl {c}: {n}" for c, n in sorted(misfires.items()))
    if total < 3:
        return [Finding(INFO, f"A few isolated misfires ({counts})",
                        "One or two misfires per drive is normal noise.")]
    others = (total - misfires[worst]) / max(1, len(misfires) - 1)
    if misfires[worst] >= max(3, 2 * others):
        return [Finding(PROBLEM, f"Cylinder {worst} is misfiring ({counts})",
                        "One cylinder has far more misfires than the others; "
                        "below the threshold for a code, this is a typical gentle shake.",
                        [f"Swap the cylinder {worst} coil with another cylinder, clear the "
                         "counts, and see if the misfires follow the coil.",
                         "Then swap the spark plug the same way; if neither moves it, test "
                         "the injector and compression on that cylinder."])]
    return [Finding(CHECK, f"Misfires on several cylinders ({counts})",
                    "Spread-out misfires point to a shared cause.",
                    ["Check for vacuum leaks and fuel pressure; check fuel trims above."])]


def _num(row, key):
    return isinstance(row.get(key), (int, float))


def diagnose(codes, history, misfires=None, engine=None):
    findings = code_findings(codes) + live_findings(history, misfires, engine)
    if any(f.level in (PROBLEM, CHECK) for f in findings):
        # Something in the data can explain a shake, so don't point at the mounts yet
        findings = [f for f in findings if f.title != HEALTHY_TITLE]
    return sorted(findings, key=lambda f: ORDER[f.level])


def report(codes, history, misfires=None, engine=None):
    lines = ["OBD Scanner report", "=" * 40, ""]
    lines.append("Trouble codes:")
    lines += [f"  {c} ({k}{', ' + m[0] if m else ''}) {d}" for c, k, d, *m in codes or []] \
        or ["  none"]
    if codes is None:
        lines[-1] = "  unknown (not read, or the car didn't answer)"
    lines.append("")
    if history:
        lines.append(f"Live data averages over the last {min(len(history), 60)} readings:")
        recent = history[-60:]
        for key in sorted({k for r in recent for k in r if not k.startswith("_")}):
            v = _vals(history, key, recent)
            if v:
                lines.append(f"  {key}: avg {mean(v):.2f}  min {min(v):.2f}  max {max(v):.2f}")
        lines.append("")
    if misfires:
        lines.append("Misfire counts: " + ", ".join(f"cyl {c}: {n}" for c, n in misfires.items()))
        lines.append("")
    lines.append("Findings:")
    for f in diagnose(codes, history, misfires, engine):
        lines.append(f"[{f.level.upper()}] {f.title}")
        lines.append(f"    {f.why}")
        lines += [f"    - {t}" for t in f.tips]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Shake checklist: each cause of an engine vibration, and what the data says
# ---------------------------------------------------------------------------
SUSPECT, UNLIKELY, RULED_OUT, UNTESTED, MANUAL = (
    "Suspect", "Unlikely", "Ruled out", "Not tested yet", "Check by hand")


@dataclass
class Cause:
    name: str
    status: str
    evidence: str


def _warm(rows):
    return [r for r in rows if _num(r, "COOLANT_TEMP") and r["COOLANT_TEMP"] >= 80
            and _num(r, "RPM")]


def _trim(history, rows, need):
    if len(rows) < need:
        return None
    s, l = _avg(history, "SHORT_FUEL_TRIM_1", rows), _avg(history, "LONG_FUEL_TRIM_1", rows)
    return None if s is None or l is None else s + l


PETROL_ONLY = ("Vacuum or air leak", "Low fuel pressure", "Leaking injector",
               "O2 sensor or fuel control")


def shake_checklist(codes, history, misfires=None, engine=None):
    out = _shake_checklist(codes, history, misfires)
    if (engine or {}).get("fuel") == "diesel":
        # these are judged from fuel trims and O2 sensors, which diesels don't have
        out = [Cause(c.name, c.status, "Petrol-only check: diesels have no fuel trims, so "
                                       "only trouble codes can point here")
               if c.status == UNTESTED and c.name.startswith(PETROL_ONLY) else c for c in out]
    return out


def _shake_checklist(codes, history, misfires=None):
    warm = _warm(history)
    idle = [r for r in warm if r["RPM"] < 1100][-60:]
    cruise = [r for r in warm if 2200 <= r["RPM"] <= 3000][-30:]
    t_idle, t_cruise = _trim(history, idle, 10), _trim(history, cruise, 8)
    unread = codes is None
    codes = codes or []
    no_misfire = "misfire codes not read" if unread else "no misfire codes"
    code_ids = {row[0] for row in codes}
    trans_codes = sorted({row[0] for row in codes
                          if is_transmission(row[0], row[3] if len(row) > 3 else "")})
    out = []

    # 1. Misfire / weak cylinder
    mis_codes = sorted(c for c in code_ids if c.startswith("P030") or c[:4] in ("P020", "P035"))
    rpm_sd = pstdev(_vals(history, "RPM", idle)) if len(idle) >= 15 else None
    adv = _vals(history, "TIMING_ADVANCE", idle)
    adv_sd = pstdev(adv) if len(adv) >= 15 else None
    total = sum(misfires.values()) if misfires else 0
    if mis_codes:
        out.append(Cause("Misfire or weak cylinder", SUSPECT, "Codes: " + ", ".join(mis_codes)))
    elif misfires and total >= 3:
        worst = max(misfires, key=misfires.get)
        out.append(Cause("Misfire or weak cylinder", SUSPECT,
                         f"Misfire counts: {total} in total, most on cylinder {worst}"))
    elif adv_sd is not None and adv_sd > 4:
        out.append(Cause("Misfire or weak cylinder", SUSPECT,
                         f"Timing keeps shifting at idle (±{adv_sd:.1f}°): the ECU is "
                         "smoothing out a weak cylinder"))
    elif misfires is not None:
        out.append(Cause("Misfire or weak cylinder", RULED_OUT,
                         f"Misfire counts near zero ({total}), {no_misfire}"))
    elif adv_sd is not None and rpm_sd is not None:
        out.append(Cause("Misfire or weak cylinder", UNLIKELY,
                         f"{no_misfire.capitalize()}, and a steady idle (this car doesn't report "
                         "misfire counts, so a very mild one can't be fully excluded)"))
    else:
        out.append(Cause("Misfire or weak cylinder", UNTESTED,
                         "Needs a minute of warm idle" + ("" if misfires is not None else
                                                          "; no misfire counts from this car")))

    # 2. Vacuum / air leak
    if t_idle is None:
        out.append(Cause("Vacuum or air leak (intake, injector O-rings)", UNTESTED,
                         "Needs a minute of warm idle"))
    elif t_idle > 10 and (t_cruise is None or t_cruise < t_idle - 6):
        out.append(Cause("Vacuum or air leak (intake, injector O-rings)", SUSPECT,
                         f"Fuel trims +{t_idle:.0f}% at idle"
                         + (f", {t_cruise:+.0f}% at 2500 rpm" if t_cruise is not None else "")))
    elif t_idle <= 8:
        out.append(Cause("Vacuum or air leak (intake, injector O-rings)", RULED_OUT,
                         f"Fuel trims {t_idle:+.0f}% at idle (normal)"))
    else:
        out.append(Cause("Vacuum or air leak (intake, injector O-rings)", UNLIKELY,
                         f"Fuel trims {t_idle:+.0f}% at idle, borderline"))

    # 3. Fuel delivery
    name = "Low fuel pressure (pump, filter, new fuel hose)"
    if t_idle is None:
        out.append(Cause(name, UNTESTED, "Needs a minute of warm idle"))
    elif t_idle > 10 and t_cruise is not None and t_cruise > 10:
        out.append(Cause(name, SUSPECT, f"Lean at idle (+{t_idle:.0f}%) and at 2500 rpm "
                                        f"(+{t_cruise:.0f}%)"))
    elif t_cruise is not None and t_cruise <= 8:
        out.append(Cause(name, RULED_OUT, f"Trims normal at 2500 rpm ({t_cruise:+.0f}%), "
                                          "so the fuel supply keeps up"))
    elif t_idle <= 8:
        out.append(Cause(name, UNLIKELY, "Trims normal at idle; hold 2500 rpm for 30 s to confirm"))
    else:
        out.append(Cause(name, UNTESTED, "Hold 2500 rpm for 30 s to tell this from a vacuum leak"))

    # 4. Rich mixture / leaking injector
    name = "Leaking injector or rich mixture"
    if t_idle is None:
        out.append(Cause(name, UNTESTED, "Needs a minute of warm idle"))
    elif t_idle < -10:
        out.append(Cause(name, SUSPECT, f"Fuel trims {t_idle:.0f}% at idle (ECU removing fuel)"))
    else:
        out.append(Cause(name, RULED_OUT if t_idle >= -8 else UNLIKELY,
                         f"Fuel trims {t_idle:+.0f}% at idle"))

    # 5. Idle speed / throttle body
    name = "Idle too low or uneven (dirty throttle body)"
    idle_codes = sorted(code_ids & {"P0505", "P0506", "P0507"})
    if idle_codes:
        out.append(Cause(name, SUSPECT, "Codes: " + ", ".join(idle_codes)))
    elif rpm_sd is None:
        out.append(Cause(name, UNTESTED, "Needs a minute of warm idle"))
    else:
        avg_rpm = mean(_vals(history, "RPM", idle))
        bad = avg_rpm < 620 or rpm_sd > 35
        out.append(Cause(name, SUSPECT if bad else RULED_OUT,
                         f"Idle {avg_rpm:.0f} rpm, varying ±{rpm_sd:.0f} rpm"
                         + (" (normal 650–800, ±25)" if bad else "")))

    # 6. Cooling system after the radiator job
    name = "Cooling (air after radiator job, thermostat)"
    cool = _vals(history, "COOLANT_TEMP", history[-60:])
    run_time = _vals(history, "RUN_TIME", history[-5:])
    if not cool:
        out.append(Cause(name, UNTESTED, "No coolant temperature yet"))
    elif max(cool) > 105:
        out.append(Cause(name, SUSPECT, f"Coolant reached {max(cool):.0f} °C"))
    elif mean(cool) < 75 and run_time and run_time[-1] > 600:
        out.append(Cause(name, SUSPECT, f"Only {mean(cool):.0f} °C after "
                                        f"{run_time[-1] / 60:.0f} min: thermostat stuck open"))
    elif mean(cool) >= 80:
        out.append(Cause(name, RULED_OUT, f"Coolant steady at {mean(cool):.0f} °C"))
    else:
        out.append(Cause(name, UNTESTED, f"Engine still warming up ({mean(cool):.0f} °C)"))

    # 7. Charging system
    name = "Alternator or battery (weak spark, heavy load)"
    volts = _vals(history, "CONTROL_MODULE_VOLTAGE", [r for r in history[-30:]
                                                       if _num(r, "RPM") and r["RPM"] > 400])
    if not volts:
        out.append(Cause(name, UNTESTED, "Needs the engine running"))
    else:
        v = mean(volts)
        out.append(Cause(name, RULED_OUT if 13.2 <= v <= 15.0 else SUSPECT,
                         f"Charging at {v:.1f} V (normal 13.5–14.7)"))

    # 8. O2 sensor / fuel control
    name = "O2 sensor or fuel control fault"
    o2_codes = sorted(c for c in code_ids if c[:4] in ("P013", "P014", "P015", "P016"))
    loop = [r.get("FUEL_STATUS") for r in history[-10:] if isinstance(r.get("FUEL_STATUS"), str)]
    o2 = _vals(history, "O2_B1S1", idle)
    wb = _vals(history, "WB_LAMBDA", idle)
    if o2_codes:
        out.append(Cause(name, SUSPECT, "Codes: " + ", ".join(o2_codes)))
    elif loop and ("fault" in loop[-1].lower() or "failure" in loop[-1].lower()):
        out.append(Cause(name, SUSPECT, f"ECU reports: {loop[-1]}"))
    elif len(o2) >= 20 and (max(o2) < 0.3 or min(o2) > 0.6):
        out.append(Cause(name, SUSPECT, "Front O2 sensor is stuck, not switching"))
    elif len(o2) >= 20 or len(wb) >= 10:
        out.append(Cause(name, RULED_OUT, "Sensor responding, fuel control in closed loop"
                         if loop else "Sensor responding normally"))
    else:
        out.append(Cause(name, UNTESTED, "Needs a minute of warm idle"))

    # 9. Automatic gearbox: torque converter lock-up shudder
    name = "Torque converter shudder (automatic only)"
    tcc = [c for c in trans_codes if c in ("P0740", "P0741", "P0742", "P0743", "P0744")]
    if tcc:
        out.append(Cause(name, SUSPECT, "Codes: " + ", ".join(tcc)))
    elif trans_codes:
        out.append(Cause(name, SUSPECT, "Gearbox codes: " + ", ".join(trans_codes)))
    else:
        out.append(Cause(name, MANUAL,
                         ("Codes not read. " if unread else "No gearbox codes. ")
                         + "If the shake comes at a steady 60–90 km/h on light "
                         "throttle and stops when you press harder or lift off, suspect the "
                         "torque converter: change the gearbox fluid first"))

    # 10-11. What the computer can't see
    out.append(Cause("Engine or gearbox mounts", MANUAL,
                     "Compare the shake in Drive vs Neutral and with A/C on vs off; if it "
                     "changes, the mounts are the likely cause"))
    out.append(Cause("Parts touching the body (after radiator job)", MANUAL,
                     "Check radiator supports, fan shroud, A/C lines and exhaust hangers"))
    return out
