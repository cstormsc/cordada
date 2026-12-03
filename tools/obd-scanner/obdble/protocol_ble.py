"""pyserial handler for "ble://<address>" URLs (see obdble/__init__.py)."""

import asyncio
import logging
import threading

from serial.serialutil import PortNotOpenError, SerialBase, SerialException, Timeout

# (service, notify characteristic, write characteristic) used by common adapters
KNOWN = [
    ("0000fff0-0000-1000-8000-00805f9b34fb", "0000fff1-0000-1000-8000-00805f9b34fb",
     "0000fff2-0000-1000-8000-00805f9b34fb"),   # most generic ELM327 BLE clones
    ("0000ffe0-0000-1000-8000-00805f9b34fb", "0000ffe1-0000-1000-8000-00805f9b34fb",
     "0000ffe1-0000-1000-8000-00805f9b34fb"),   # HM-10 style clones
    ("000018f0-0000-1000-8000-00805f9b34fb", "00002af0-0000-1000-8000-00805f9b34fb",
     "00002af1-0000-1000-8000-00805f9b34fb"),   # Vgate iCar Pro BLE
    ("e7810a71-73ae-499d-8c15-faa9aef0c3f2", "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f",
     "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"),   # Vlinker, OBDLink CX
]
SKIP_SERVICES = ("00001800-", "00001801-", "0000180a-", "0000180f-")
CHUNK = 20  # bytes per BLE write; safe for every adapter
log = logging.getLogger("obd")  # same log file as the rest of the app
last_error = ""  # why the last connection failed, for the app's message


def find_channels(services):
    """Picks (notify_char, write_char) from a bleak service collection."""
    by_uuid = {s.uuid.lower(): s for s in services}
    for svc, notify, write in KNOWN:
        s = by_uuid.get(svc)
        if s:
            chars = {c.uuid.lower(): c for c in s.characteristics}
            if notify in chars and write in chars:
                return chars[notify], chars[write]
    for s in services:  # unknown adapter: first service with notify + write
        if s.uuid.lower().startswith(SKIP_SERVICES):
            continue
        notify = next((c for c in s.characteristics if "notify" in c.properties
                       or "indicate" in c.properties), None)
        write = next((c for c in s.characteristics if "write" in c.properties
                      or "write-without-response" in c.properties), None)
        if notify and write:
            return notify, write
    raise SerialException("This Bluetooth device doesn't look like an OBD adapter "
                          "(no serial-style service found).")


class Serial(SerialBase):
    def open(self):
        global last_error
        if self._port is None:
            raise SerialException("Port must be configured before it can be used.")
        if self.is_open:
            raise SerialException("Port is already open.")
        self.address = self._port.split("://", 1)[1].strip("/")
        self._client = None
        self._buf = bytearray()
        self._cond = threading.Condition()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        try:
            self._call(self._connect(), 90)
        except Exception as e:
            last_error = (str(e) or type(e).__name__).rstrip(".")
            log.error("Bluetooth LE connection failed: %s", last_error)
            self._stop_loop()
            self._loop = None  # nothing left to close
            raise SerialException(f"Could not connect to Bluetooth device: {last_error}") from e
        last_error = ""
        self.is_open = True

    def _call(self, coro, timeout):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    async def _connect(self):
        from bleak import BleakClient, BleakScanner

        # macOS connects far more reliably to a device it has just seen in a scan
        log.info("Bluetooth LE: looking for %s", self.address)
        device = await BleakScanner.find_device_by_address(self.address, timeout=15)
        if device is None:
            raise SerialException(
                "the adapter isn't advertising. It stops doing that while it's connected "
                "to something else (a phone app, another computer, or a stuck earlier "
                "connection): unplug it for 10 seconds and try again")
        log.info("Bluetooth LE: found %r", getattr(device, "name", None))
        error = None
        for attempt in range(3):
            if attempt:
                log.info("Bluetooth LE: retrying connection (%d)", attempt + 1)
                await asyncio.sleep(2)
            self._client = BleakClient(device, disconnected_callback=self._on_disconnect)
            try:
                await self._client.connect(timeout=20)
                for svc in self._client.services:
                    log.info("Bluetooth LE service %s: %s", svc.uuid, ", ".join(
                        f"{c.uuid} [{'/'.join(c.properties)}]" for c in svc.characteristics))
                notify, write = find_channels(self._client.services)
                log.info("Bluetooth LE: reading from %s, writing to %s", notify.uuid, write.uuid)
                self._write_char = write
                self._write_response = "write-without-response" not in write.properties
                await self._client.start_notify(notify, self._on_data)
                return
            except SerialException:
                await self._safe_disconnect()
                raise  # not an OBD adapter; retrying won't help
            except Exception as e:
                error = e
                log.warning("Bluetooth LE connection attempt %d failed: %s", attempt + 1, e)
                await self._safe_disconnect()  # never leave a half-open connection behind
        raise error

    async def _safe_disconnect(self):
        try:
            if self._client is not None:
                await self._client.disconnect()
        except Exception:
            pass

    def _on_data(self, _sender, data):
        with self._cond:
            self._buf.extend(data)
            self._cond.notify_all()

    def _on_disconnect(self, _client):
        log.info("Bluetooth LE: adapter disconnected")
        self.is_open = False
        with self._cond:
            self._cond.notify_all()

    def _stop_loop(self):
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(2)

    def close(self):
        if getattr(self, "_loop", None) is None:
            return
        try:
            self._call(self._safe_disconnect(), 5)
        except Exception:
            pass
        self.is_open = False
        self._stop_loop()
        self._loop = None

    def _reconfigure_port(self):
        pass  # baud rate etc. mean nothing over BLE

    @property
    def in_waiting(self):
        with self._cond:
            return len(self._buf)

    def read(self, size=1):
        if not self.is_open:
            raise PortNotOpenError()
        timeout = Timeout(self._timeout)
        with self._cond:
            while len(self._buf) < size and self.is_open and not timeout.expired():
                left = timeout.time_left()
                self._cond.wait(0.5 if left is None else min(left, 0.5))
            data = bytes(self._buf[:size])
            del self._buf[:size]
        return data

    def write(self, data):
        if not self.is_open:
            raise PortNotOpenError()
        data = bytes(data)

        async def send():
            for i in range(0, len(data), CHUNK):
                await self._client.write_gatt_char(self._write_char, data[i:i + CHUNK],
                                                   response=self._write_response)
        self._call(send(), 10)
        return len(data)

    def flush(self):
        pass

    def reset_input_buffer(self):
        with self._cond:
            self._buf.clear()

    def reset_output_buffer(self):
        pass
