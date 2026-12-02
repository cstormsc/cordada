# OBD Scanner

A small Mac app for a Bluetooth (or USB) ELM327 OBD-II adapter. Built for a
2012 Suzuki SX4 (ISO 15765-4 CAN, 11-bit, 500 kbaud), but works on any
OBD-II petrol car.

- Reads stored and pending trouble codes, and clears them.
- Reads per-cylinder misfire counts (Mode 06) when the car reports them.
- Shows live data: rpm, fuel trims, coolant, air flow, O2 sensors, timing,
  load, charging voltage, open/closed loop.
- Turns codes and live data into findings with repair tips.
- Records live data to CSV and saves a text report, in `~/Documents/OBD Scanner/`.

Tips are guidance from typical values, not a definitive diagnosis.

## Install on the Mac

1. Install Python 3 from <https://www.python.org/downloads/macos/> (it includes Tk).
2. In Terminal, in this folder:

   ```bash
   ./build_mac_app.sh
   ```

3. Drag `dist/OBD Scanner.app` into Applications. The first time, right-click it
   and choose **Open** (the app is not signed).

To run it without building, double-click `Run OBD Scanner.command`.

## Use

1. Plug the adapter into the port under the dashboard, ignition on.
2. Pair it in System Settings → Bluetooth (PIN usually `1234` or `0000`).
3. Open the app, pick the adapter (for example `/dev/cu.OBDII`), keep the
   protocol on **CAN 11-bit 500k (SX4)** and press **Connect**.
   If it fails, try **Auto-detect**.
4. For a vibration check: warm the engine fully, idle 2 minutes, hold
   2500 rpm for 30 seconds, then idle again. The tips update as data comes in.

Choose **Demo (no car)** to try the app without the car.

If the adapter never appears in the list, it is probably Bluetooth LE only,
which macOS doesn't expose as a serial port.
