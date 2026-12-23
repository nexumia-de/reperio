"""The Bluetooth adapter and the devices nearby, from BlueZ on the
system bus (D-Bus API of 5.79, docs/linux-mapping.md, "Networks and
devices nearby"). Blocks: for a worker thread. No GTK."""
import logging
import time

from gi.repository import GLib

from reperio.platform.dbus import DBusUnavailable

log = logging.getLogger(__name__)

NAME = "org.bluez"
ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"
IN_PROGRESS = "org.bluez.Error.InProgress"
SCAN_SECONDS = 12  # an inquiry of classic Bluetooth takes about 10


class Bluez:
    def __init__(self, bus, wait=time.sleep):
        """`bus` is a reperio.platform.dbus.Bus on the system bus."""
        self._bus = bus
        self._wait = wait

    def available(self):
        return self._bus.has_owner(NAME)

    def powered(self):
        """Whether an adapter is on; None when there is none."""
        adapters = self._adapters()
        return any(adapters.values()) if adapters else None

    def power_on(self):
        """Ask every adapter to turn on; one that refuses is logged."""
        for adapter in self._adapters():
            try:
                self._bus.set_property(NAME, adapter, ADAPTER, "Powered",
                                       GLib.Variant("b", True))
            except DBusUnavailable as error:
                log.info("the Bluetooth adapter was not turned on: %s",
                         error.name or "no answer")

    def scan(self):
        """The name of each device nearby, "" for one without, connected
        ones first, then the nearest; None when no adapter is on."""
        adapters = [path for path, on in self._adapters().items() if on]
        if not adapters:
            return None
        started = []
        try:
            for adapter in adapters:
                # Before the call: one that gets no answer in time may
                # still have started the scan.
                started.append(adapter)
                self._start(adapter)
            self._wait(SCAN_SECONDS)
            # Before the scan stops: then BlueZ forgets the RSSI, which
            # tells a device it hears from one it only knows.
            objects = self._objects()
        finally:
            for adapter in started:
                try:
                    self._bus.call(NAME, adapter, ADAPTER, "StopDiscovery")
                except DBusUnavailable as error:
                    log.info("the Bluetooth scan was not stopped: %s",
                             error.name or "no answer")
        devices = [interfaces[DEVICE] for interfaces in objects.values()
                   if DEVICE in interfaces]
        near = [d for d in devices if d.get("Connected") or "RSSI" in d]
        near.sort(key=lambda d: (not d.get("Connected"),
                                 -d.get("RSSI", -200)))
        # Not Alias: it is the address for a device without a name.
        return [_name(d) for d in near]

    def _start(self, adapter):
        try:
            self._bus.call(NAME, adapter, ADAPTER, "StartDiscovery")
        except DBusUnavailable as error:
            if error.name != IN_PROGRESS:
                raise
            # A scan of ours that could not be stopped still goes on.

    def _adapters(self):
        """{path: whether it is on}"""
        return {path: bool(interfaces[ADAPTER].get("Powered"))
                for path, interfaces in self._objects().items()
                if ADAPTER in interfaces}

    def _objects(self):
        return self._bus.call(NAME, "/", "org.freedesktop.DBus.ObjectManager",
                              "GetManagedObjects")[0]


def _name(device):
    return (device.get("Name") or "").strip()
