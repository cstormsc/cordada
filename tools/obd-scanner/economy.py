"""Fuel economy from OBD-II data.

Most 2012 cars don't report fuel use directly (PID 0x5E), so fuel flow is
worked out from the air flow sensor: fuel = air / air-fuel ratio. That is
usually within 5–10%; the calibration setting corrects it after a fill-up.
"""

import time

DENSITY = 745.0  # grams of petrol per litre
DIESEL_DENSITY = 832.0
STOICH = 14.7

UNITS = ["L/100 km", "km/L", "mpg (US)", "mpg (UK)"]

# Approximate official combined ratings, in L/100 km (the app adds the user's own car)
STOCK = {
    "Suzuki SX4 1.6 (M16A, 120 PS)": 6.8,
    "Suzuki SX4 2.0 (J20A, 150 hp)": 9.4,
}


def fuel_lph(row, fuel="petrol"):
    """Fuel flow in litres per hour for one reading, or None if it can't be worked out."""
    rate = row.get("FUEL_RATE")
    if isinstance(rate, (int, float)):
        return float(rate)
    if fuel == "diesel":
        return None  # a diesel's air-fuel ratio varies too much to work fuel out from air
    maf = row.get("MAF")
    if not isinstance(maf, (int, float)):
        return None
    status = row.get("FUEL_STATUS") or ""
    throttle = row.get("THROTTLE_POS")
    rpm = row.get("RPM")
    if ("fuel cut" in status and isinstance(throttle, (int, float)) and throttle < 20
            and isinstance(rpm, (int, float)) and rpm > 1300):
        return 0.0  # coasting in gear: the injectors are off
    lam = row.get("WB_LAMBDA")
    if not (isinstance(lam, (int, float)) and 0.6 < lam < 1.5):
        lam = row.get("COMMANDED_EQUIV_RATIO")
    if isinstance(lam, (int, float)) and 0.6 < lam < 1.5:
        afr = STOICH * lam
    elif status.startswith("Open loop due to engine load"):
        afr = 12.8  # full load enrichment
    else:
        afr = STOICH
    return maf / afr * 3600 / DENSITY


def convert(l_per_100km, unit):
    """From L/100 km to the chosen unit (None stays None)."""
    if l_per_100km is None or l_per_100km <= 0:
        return None
    if unit == "L/100 km":
        return l_per_100km
    if unit == "km/L":
        return 100 / l_per_100km
    if unit == "mpg (US)":
        return 235.215 / l_per_100km
    if unit == "mpg (UK)":
        return 282.481 / l_per_100km
    raise ValueError(unit)


def better(a, b, unit):
    """True if economy a is better than b in this unit."""
    return a < b if unit == "L/100 km" else a > b


def fmt(l_per_100km, unit):
    v = convert(l_per_100km, unit)
    return "–" if v is None else f"{v:.1f} {unit}"


class Trip:
    """Adds up distance and fuel from readings as they arrive."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.distance_km = 0.0
        self.fuel_l = 0.0
        self.idle_fuel_l = 0.0
        self.seconds = 0.0
        self.hard_seconds = 0.0   # time with the pedal near the floor
        self.last_t = None
        self.instant_lph = None
        self.instant_speed = None

    def update(self, row, t=None, calibration=1.0, fuel="petrol"):
        t = time.time() if t is None else t
        lph = fuel_lph(row, fuel)
        speed = row.get("SPEED")
        lph = None if lph is None else lph * calibration
        self.instant_lph = lph
        self.instant_speed = speed if isinstance(speed, (int, float)) else None
        if self.last_t is not None and lph is not None and self.instant_speed is not None:
            dt = min(t - self.last_t, 5.0)  # ignore gaps (e.g. the adapter dropped out)
            if dt > 0:
                self.seconds += dt
                self.distance_km += self.instant_speed * dt / 3600
                used = lph * dt / 3600
                self.fuel_l += used
                if self.instant_speed < 3:
                    self.idle_fuel_l += used
                tps = row.get("THROTTLE_POS")
                if isinstance(tps, (int, float)) and tps > 60:
                    self.hard_seconds += dt
        self.last_t = t

    @property
    def instant_l100(self):
        if self.instant_lph is None or not self.instant_speed or self.instant_speed < 3:
            return None
        return self.instant_lph / self.instant_speed * 100

    @property
    def average_l100(self):
        if self.distance_km < 0.2:
            return None
        return self.fuel_l / self.distance_km * 100


def tips(trip, engine, unit, history, fuel="petrol"):
    """Short reasons the economy may be worse than stock, from this trip's data."""
    out = []
    avg = trip.average_l100
    stock = STOCK.get(engine)
    if fuel == "diesel" and trip.instant_lph is None and history:
        return ["This diesel doesn't report its fuel rate over OBD-II, so fuel use can't be "
                "measured (it can't be worked out from air flow on a diesel)."]
    if avg is None:
        return ["Drive at least a few hundred metres to get a trip average."]
    if stock and avg > stock * 1.15:
        out.append(f"This trip used {avg / stock - 1:.0%} more fuel than the official combined "
                   f"rating ({fmt(stock, unit)}). Short trips, city traffic and A/C "
                   "explain a lot of that; the points below are what the data can see.")
    elif stock:
        out.append(f"Within about 15% of the official combined rating ({fmt(stock, unit)}).")
    if trip.fuel_l > 0 and trip.idle_fuel_l / trip.fuel_l > 0.15:
        out.append(f"{trip.idle_fuel_l / trip.fuel_l:.0%} of the fuel went on idling.")
    if trip.seconds > 60 and trip.hard_seconds / trip.seconds > 0.1:
        out.append(f"Pedal near the floor {trip.hard_seconds / trip.seconds:.0%} of the time; "
                   "gentler acceleration saves fuel.")
    warm = [r for r in history[-120:] if isinstance(r.get("COOLANT_TEMP"), (int, float))]
    if warm and len(warm) > 30 and max(r["COOLANT_TEMP"] for r in warm) < 80:
        out.append("The engine never reached normal temperature: a cold engine runs rich. "
                   "If this happens on longer drives, check the thermostat.")
    trims = [r.get("SHORT_FUEL_TRIM_1", 0) + r.get("LONG_FUEL_TRIM_1", 0) for r in history[-120:]
             if isinstance(r.get("LONG_FUEL_TRIM_1"), (int, float))]
    if fuel == "petrol" and trims and sum(trims) / len(trims) < -10:
        out.append("Fuel trims are strongly negative: the engine is getting too much fuel "
                   "(leaking injector, high fuel pressure). See the Shake check tab.")
    return out
