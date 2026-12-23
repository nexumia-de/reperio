"""Bluetooth on or off through gnome-settings-daemon's rfkill service
(org.gnome.SettingsDaemon.Rfkill on the session bus), which Phosh's
Bluetooth quick setting uses, and BlueZ: with the airplane mode of
Bluetooth off, the adapter can still be off (docs/linux-mapping.md,
"Networks and devices nearby"). Blocks: for a worker thread."""
import time

from gi.repository import GLib

from reperio.platform.dbus import DBusUnavailable

NAME = "org.gnome.SettingsDaemon.Rfkill"
PATH = "/org/gnome/SettingsDaemon/Rfkill"
INTERFACE = "org.gnome.SettingsDaemon.Rfkill"

POWER_ON_SECONDS = 10
_STEP = 0.5


class Bluetooth:
    def __init__(self, bus, bluez, wait=time.sleep, clock=time.monotonic):
        """`bus` is the session bus, `bluez` a
        reperio.platform.bluez.Bluez."""
        self._bus = bus
        self._bluez = bluez
        self._wait = wait
        self._clock = clock

    def available(self):
        if not self._bus.has_owner(NAME):
            return False
        try:
            return bool(self._bus.get_property(
                NAME, PATH, INTERFACE, "BluetoothHasAirplaneMode"))
        except DBusUnavailable:
            return False

    def get(self):
        """Whether Bluetooth is on; None when it is not switched off and
        BlueZ has no adapter all the same."""
        known = self._bluez.available()
        powered = self._bluez.powered() if known else None
        if powered is not None:
            return powered
        if self._bus.get_property(NAME, PATH, INTERFACE,
                                  "BluetoothAirplaneMode"):
            return False
        return None if known else True

    def set(self, on):
        """An exception when the adapter does not turn on."""
        self._bus.set_property(NAME, PATH, INTERFACE, "BluetoothAirplaneMode",
                               GLib.Variant("b", not on))
        if on and self._bluez.available():
            self._power_on()

    def _power_on(self):
        """BlueZ turns the adapter on itself when airplane mode ends, but
        not one that was off without it. It refuses while the radio is
        still blocked or a change is under way, so try again. By the
        clock, not by tries: each one that BlueZ does not answer takes
        dbus.TIMEOUT_MS, and `ring` would wait for them all."""
        end = self._clock() + POWER_ON_SECONDS
        while self._clock() < end:
            if self._bluez.powered():
                return
            self._bluez.power_on()
            self._wait(_STEP)
        if not self._bluez.powered():
            raise DBusUnavailable("the Bluetooth adapter stays off")
