# OBD Scanner

A Mac app for ELM327 OBD-II adapters (classic Bluetooth, Bluetooth LE or USB).
Built for a 2012 Suzuki SX4: it uses the standard OBD-II diagnostic connector
(SAE J1962) and services (SAE J1979) over ISO 15765-4 CAN, 11-bit, 500 kbaud.
It works with any OBD-II petrol car.

- **Trouble codes:** reads stored and pending codes, and clears them.
- **Misfire counts per cylinder** (Mode 06), when the car reports them.
- **Live data:** rpm, air-fuel ratio (measured and target), fuel trims,
  coolant, air flow, O2 sensors, timing, load, charging voltage and more.
- **Shake check:** lists every cause of an engine vibration the computer can
  test and marks each one *Suspect*, *Unlikely*, *Ruled out* or *Not tested
  yet*. Things it can't see, like engine mounts, are marked *Check by hand*.
- **Diagnosis and tips:** turns codes and live data into repair tips.
- **Performance vs stock:** compares air-fuel ratio, fuel correction, idle,
  timing, charging, catalytic converter and, with the full-throttle test,
  estimated power, breathing (volumetric efficiency) and full-load mixture
  with stock values for the 1.6 M16A or 2.0 J20A.
- **Fuel economy:** right now and trip average, in L/100 km, km/L or mpg,
  compared with the official rating, with reasons if it's worse. Worked out
  from the air flow sensor (usually within 5–10%); calibrate after a fill-up.
- **Ask Claude:** describe the symptoms and recent work; the app copies the
  full report and raw readings to the clipboard and opens claude.ai so you
  can paste it in for an analysis of all the data together.
- **Records** live data to CSV and saves a text report, in
  `~/Documents/OBD Scanner/`.

Tips and power figures are estimates from typical values, not a definitive
diagnosis or a dyno result.

## Install on the Mac

1. Install Python 3 from <https://www.python.org/downloads/macos/> (it includes Tk).
2. In Terminal, in this folder:

   ```bash
   ./build_mac_app.sh
   ```

3. Drag `dist/OBD Scanner.app` into Applications. The first time, right-click it
   and choose **Open** (the app is not signed by Apple). Allow Bluetooth when asked.

To run it without building, double-click `Run OBD Scanner.command`
(macOS will ask to allow Bluetooth for Terminal).

## Update to a new version

```bash
cd ~/obd-scanner-src && git pull
```

```bash
cd tools/obd-scanner && bash build_mac_app.sh
```

Then replace the copy in Applications with the new `dist/OBD Scanner.app`.

## Use

1. Plug the adapter into the port under the dashboard, ignition on.
2. **Classic Bluetooth adapter:** pair it in System Settings → Bluetooth
   (PIN usually `1234` or `0000`); it then appears in the adapter list as
   something like `/dev/cu.OBDII`.
   **Bluetooth LE adapter** (often sold as "BLE", "4.0" or "for iPhone"): don't
   pair it; press **Find Bluetooth LE** and it appears as `BLE: <name>`.
3. Keep the protocol on **CAN 11-bit 500k (SX4)** and press **Connect**.
   If it fails, try **Auto-detect**.
4. For the shake check: warm the engine fully, idle 2 minutes, hold 2500 rpm
   for 30 seconds, then idle again.
5. Pick your engine on the **Performance vs stock** tab. The full-throttle
   test is optional; do it only somewhere safe and legal, with a passenger at
   the laptop.

Choose **Demo (no car)** to try the app without the car.

## If the car doesn't answer

Some SX4s (mostly outside the US) talk over K-line instead of CAN, and only
answer when the engine computer is addressed directly. If CAN gets no answer,
the app tries every protocol in turn (K-line KWP2000 and ISO 9141-2, with and
without Suzuki addressing, CAN, J1850). The first connection can take about
2 minutes; the app remembers what worked, so later ones are quick. If nothing
answers, the adapter probably can't do K-line: a genuine-chip adapter
(for example OBDLink or Vgate vLinker) will.

## Linux

Works on any Linux with a desktop (Ubuntu, Debian, Raspberry Pi OS, Fedora...):

    cd obd-scanner && ./run_linux.sh

The first run installs what it needs and adds you to the `dialout` group so the
app can use a USB adapter; log out and back in once after that. USB adapters
appear as `/dev/ttyUSB0`; Bluetooth LE adapters are found with
"Find Bluetooth LE". Saved files go to `~/Documents/OBD Scanner`.

## USB adapters

Plug the adapter in and the app selects it by itself ("Adapter plugged in").
On a Mac it's listed as `USB: usbserial-…`, on Linux as `USB: ttyUSB0`. If the
adapter has an HS-CAN / MS-CAN switch, leave it on HS-CAN.

## While connecting

The bar at the bottom shows each step (adapter found, battery voltage, which
protocol is being tried) and a timer; press Cancel to stop. If something goes
wrong it says what to do: adapter unplugged, used by another program, no
permission (Linux), engine off, or no protocol answered. If the adapter is
unplugged or the Bluetooth link drops while connected, the app says so and
you can simply Connect again.

## Other cars

The app works with any petrol or diesel car with OBD-II (US cars from 1996,
European petrol cars from 2001, diesels from 2004). Pick your car in the **Car**
list at the top; if it isn't there, choose **Other car…** and enter the engine
size, power, fuel, cylinders, turbo, and optionally the official fuel figure.
The checks then use that car:

- Performance vs stock compares with your engine's power, and scales the idle
  air-flow range to its size (turbo engines are judged as such).
- Diesels skip the petrol-only checks (air-fuel ratio, fuel trims, O2 sensors);
  fuel economy on a diesel needs the car to report its fuel rate.
- Misfire counts are read for your number of cylinders.

## Transmission codes

Codes from every module that answers standard OBD-II requests are read, and the
**Module** column shows where each came from (Engine or Transmission). Automatic
gearboxes usually report their emissions-related codes (P07xx–P09xx); the app
gives repair tips for the common ones, and the Shake check includes torque
converter shudder. Maker-specific gearbox codes and data need a scanner that
reads the gearbox module itself. On K-line cars that need direct addressing,
only the engine computer is asked.
