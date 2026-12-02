"""Compares the engine's air-fuel ratio and performance with stock values.

Works from the same history of live readings as diagnosis.py (one dict per
reading, oldest first). Figures for the engines are approximate factory values;
power from air flow is an estimate (about ±15%), not a dyno result.
"""

from dataclasses import dataclass
from statistics import mean, pstdev

STOICH = 14.7  # petrol air-fuel ratio at lambda 1.0

ENGINES = {
    "1.6 M16A VVT (120 PS)": {"litres": 1.586, "kw": 88, "idle_maf": (1.8, 3.2)},
    "2.0 J20A (150 hp)": {"litres": 1.995, "kw": 112, "idle_maf": (2.2, 3.8)},
}

GOOD, WARN, BAD, NONE = "good", "check", "bad", "–"


@dataclass
class Metric:
    name: str
    yours: str
    stock: str
    verdict: str
    note: str = ""


def _vals(rows, key):
    return [r[key] for r in rows if isinstance(r.get(key), (int, float))]


def _avg(rows, key):
    v = _vals(rows, key)
    return mean(v) if v else None


def _judge(value, lo, hi, margin):
    if value is None:
        return NONE
    if lo <= value <= hi:
        return GOOD
    if lo - margin <= value <= hi + margin:
        return WARN
    return BAD


def measured_afr(row):
    lam = row.get("WB_LAMBDA")
    return STOICH * lam if isinstance(lam, (int, float)) and lam > 0 else None


def target_afr(row):
    lam = row.get("COMMANDED_EQUIV_RATIO")
    return STOICH * lam if isinstance(lam, (int, float)) and lam > 0 else None


def air_density(row):
    """g per litre, from intake temperature and barometric pressure."""
    iat = row.get("INTAKE_TEMP")
    baro = row.get("BAROMETRIC_PRESSURE")
    t = (iat if isinstance(iat, (int, float)) else 25.0) + 273.15
    p = baro if isinstance(baro, (int, float)) and baro > 50 else 101.3
    return p * 1000 / (287.05 * t)


def volumetric_efficiency(row, litres):
    rpm, maf = row.get("RPM"), row.get("MAF")
    if not (isinstance(rpm, (int, float)) and isinstance(maf, (int, float)) and rpm > 300):
        return None
    theoretical = litres * air_density(row) * rpm / 120  # g/s (4-stroke)
    return 100 * maf / theoretical


def power_kw(maf, afr=None):
    """Rough engine power from air flow: fuel energy × ~30% efficiency."""
    afr = afr or 12.8
    return maf / afr * 43.0 * 0.30


def _warm_idle(history):
    return [r for r in history
            if isinstance(r.get("RPM"), (int, float)) and r["RPM"] < 1100
            and isinstance(r.get("COOLANT_TEMP"), (int, float)) and r["COOLANT_TEMP"] >= 80
            and (not isinstance(r.get("THROTTLE_POS"), (int, float)) or r["THROTTLE_POS"] < 25)]


def everyday_metrics(history, engine):
    """Idle and cruise comparison with stock, from normal live data."""
    spec = ENGINES[engine]
    idle = _warm_idle(history)[-60:]
    out = []
    if len(idle) < 10:
        return [Metric("Warm idle readings", f"{len(idle)} of 10 needed", "engine at 80 °C+",
                       NONE, "Let the warm engine idle for a minute.")]

    # Air-fuel ratio
    afrs = [a for a in map(measured_afr, idle) if a]
    if afrs:
        a = mean(afrs)
        out.append(Metric("Air-fuel ratio at idle (measured)", f"{a:.1f} : 1",
                          "14.4–15.0 : 1", _judge(a, 14.4, 15.0, 0.5),
                          "From the wideband (air-fuel) sensor."))
    targets = [a for a in map(target_afr, idle) if a]
    if targets:
        t = mean(targets)
        out.append(Metric("Air-fuel ratio the ECU is aiming for", f"{t:.1f} : 1", "14.7 : 1",
                          _judge(t, 14.5, 14.9, 0.4)))
    s, l = _avg(idle, "SHORT_FUEL_TRIM_1"), _avg(idle, "LONG_FUEL_TRIM_1")
    if s is not None and l is not None:
        trim = s + l
        raw = STOICH * (1 + trim / 100)
        out.append(Metric("Fuel correction at idle", f"{trim:+.1f} %", "within ±5 %",
                          _judge(trim, -5, 5, 5),
                          "How much fuel the ECU adds or removes to hold 14.7 : 1."))
        out.append(Metric("Mixture before the ECU corrects it", f"{raw:.1f} : 1", "14.7 : 1",
                          _judge(raw, 14.0, 15.4, 0.8),
                          "Above 15.4 means lean (extra air or too little fuel); "
                          "below 14.0 means rich."))
    if not afrs and not targets:
        o2 = _vals(idle, "O2_B1S1")
        if o2:
            crossings = sum(1 for a, b in zip(o2, o2[1:]) if (a - 0.45) * (b - 0.45) < 0)
            out.append(Metric("O2 sensor switching (lean ↔ rich)",
                              f"{crossings} switches in {len(o2)} readings",
                              "switches regularly", GOOD if crossings >= len(o2) // 8 else WARN,
                              "This car has a standard O2 sensor, so the exact ratio can't be "
                              "measured; regular switching means it holds about 14.7 : 1."))

    rpm = _vals(idle, "RPM")
    out.append(Metric("Idle speed", f"{mean(rpm):.0f} rpm (±{pstdev(rpm):.0f})",
                      "650–800 rpm, ±25", _judge(mean(rpm), 650, 800, 100)
                      if pstdev(rpm) <= 25 else WARN))
    maf = _avg(idle, "MAF")
    if maf is not None:
        lo, hi = spec["idle_maf"]
        out.append(Metric("Air flow at idle", f"{maf:.1f} g/s", f"{lo}–{hi} g/s",
                          _judge(maf, lo, hi, 0.8)))
    adv = _avg(idle, "TIMING_ADVANCE")
    if adv is not None:
        out.append(Metric("Ignition timing at idle", f"{adv:.0f}° (±{pstdev(_vals(idle, 'TIMING_ADVANCE')):.1f})",
                          "5–15°, steady", _judge(adv, 5, 15, 4)
                          if pstdev(_vals(idle, "TIMING_ADVANCE")) <= 4 else WARN,
                          "Timing that keeps moving at a steady idle means the ECU is "
                          "smoothing out a weak cylinder."))
    load = _avg(idle, "ENGINE_LOAD")
    if load is not None:
        out.append(Metric("Engine load at idle", f"{load:.0f} %", "15–35 %", _judge(load, 15, 35, 8)))
    cool = _avg(idle, "COOLANT_TEMP")
    out.append(Metric("Coolant temperature", f"{cool:.0f} °C", "85–95 °C", _judge(cool, 85, 97, 5)))
    volts = _avg(idle, "CONTROL_MODULE_VOLTAGE")
    if volts is not None:
        out.append(Metric("Charging voltage", f"{volts:.2f} V", "13.5–14.7 V",
                          _judge(volts, 13.5, 14.7, 0.4)))
    up, down = _vals(idle, "O2_B1S1"), _vals(idle, "O2_B1S2")
    if len(up) >= 10 and len(down) >= 10 and pstdev(up) > 0.05:
        ratio = pstdev(down) / pstdev(up)
        out.append(Metric("Catalytic converter", f"rear sensor moves {ratio:.0%} as much as front",
                          "below 50 %", GOOD if ratio < 0.5 else WARN if ratio < 0.8 else BAD,
                          "A working converter smooths the rear O2 signal."))
    return out


def full_throttle_metrics(run, engine):
    """run: readings recorded during the full-throttle test."""
    spec = ENGINES[engine]
    tps = _vals(run, "THROTTLE_POS")
    if not tps:
        return [Metric("Full-throttle test", "no data", "", NONE)]
    top = max(tps)
    pull = [r for r in run if isinstance(r.get("THROTTLE_POS"), (int, float))
            and r["THROTTLE_POS"] >= max(top - 10, 55)
            and isinstance(r.get("RPM"), (int, float)) and r["RPM"] >= 2500]
    if len(pull) < 3:
        return [Metric("Full-throttle test", f"{len(pull)} usable readings",
                       "pedal to the floor from ~2500 rpm", NONE,
                       "Not enough full-throttle data. Try again holding the pedal down longer.")]
    out = []
    max_rpm = max(_vals(pull, "RPM"))
    out.append(Metric("Highest rpm reached under full throttle", f"{max_rpm:.0f} rpm",
                      "5500+ for a full result", GOOD if max_rpm >= 5500 else WARN,
                      "" if max_rpm >= 5500 else "Power figures below are only up to this rpm."))
    out.append(Metric("Throttle opening", f"{top:.0f} %", "70 %+ (sensor raw value)",
                      GOOD if top >= 70 else WARN,
                      "" if top >= 70 else "Low maximum: check the pedal travel or throttle body."))

    best = max(pull, key=lambda r: r.get("MAF") or 0)
    peak_maf = best.get("MAF")
    afr_used = measured_afr(best) or target_afr(best)
    if isinstance(peak_maf, (int, float)):
        kw = power_kw(peak_maf, afr_used)
        stock_kw = spec["kw"]
        pct = 100 * kw / stock_kw
        verdict = GOOD if pct >= 85 else WARN if pct >= 70 else BAD
        if max_rpm < 5500:
            verdict = NONE if pct < 85 else verdict
        out.append(Metric("Estimated peak power (from air flow)",
                          f"{kw:.0f} kW / {kw * 1.36:.0f} PS at {best['RPM']:.0f} rpm",
                          f"{stock_kw} kW / {stock_kw * 1.36:.0f} PS", verdict,
                          f"{pct:.0f}% of stock. Estimate ±15%; a healthy engine reads 85–105%."))
    ves = [v for v in (volumetric_efficiency(r, spec["litres"]) for r in pull) if v]
    if ves:
        ve = max(ves)
        out.append(Metric("Breathing (volumetric efficiency)", f"{ve:.0f} %", "80–95 %",
                          _judge(ve, 80, 98, 8),
                          "How well the cylinders fill with air. Low: blocked air filter, "
                          "dirty MAF, exhaust restriction (blocked catalytic converter)."))
    targets = [a for a in map(target_afr, pull) if a]
    if targets:
        t = mean(targets)
        out.append(Metric("Air-fuel ratio the ECU aims for at full throttle", f"{t:.1f} : 1",
                          "12.5–13.2 : 1", _judge(t, 12.2, 13.3, 0.5),
                          "Stock engines run slightly rich at full load to protect the engine."))
    afrs = [a for a in map(measured_afr, pull) if a]
    if afrs:
        a = mean(afrs)
        verdict = GOOD if 12.0 <= a <= 13.3 else WARN if a <= 13.8 else BAD
        out.append(Metric("Air-fuel ratio at full throttle (measured)", f"{a:.1f} : 1",
                          "12.0–13.3 : 1", verdict,
                          "Leaner than 13.8 at full throttle risks engine damage: "
                          "check fuel pressure and the fuel filter."
                          if verdict == BAD else "From the wideband sensor."))
    elif not targets:
        out.append(Metric("Air-fuel ratio at full throttle", "not reported", "12.5–13.2 : 1", NONE,
                          "This car doesn't report the full-throttle mixture over OBD-II."))

    timing = [(r["RPM"], r["TIMING_ADVANCE"]) for r in pull
              if isinstance(r.get("TIMING_ADVANCE"), (int, float))]
    if len(timing) >= 3:
        drops = [b[1] - a[1] for a, b in zip(timing, timing[1:]) if b[0] >= a[0]]
        worst = min(drops) if drops else 0
        out.append(Metric("Ignition timing under full throttle",
                          f"{min(t for _, t in timing):.0f}–{max(t for _, t in timing):.0f}°",
                          "rises steadily with rpm", GOOD if worst > -4 else WARN,
                          "" if worst > -4 else
                          f"Timing dropped {-worst:.0f}° while rpm rose: the ECU is pulling "
                          "timing, usually because of knock. Try better fuel; check the "
                          "knock sensor and for carbon build-up."))
    return out
