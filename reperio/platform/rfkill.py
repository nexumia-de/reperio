"""Bluetooth on or off through gnome-settings-daemon's rfkill service
(org.gnome.SettingsDaemon.Rfkill on the session bus), which Phosh's
Bluetooth quick setting uses: Bluetooth is on when its airplane mode is
off."""
from gi.repository import GLib

from reperio.platform.dbus import DBusUnavailable

NAME = "org.gnome.SettingsDaemon.Rfkill"
PATH = "/org/gnome/SettingsDaemon/Rfkill"
INTERFACE = "org.gnome.SettingsDaemon.Rfkill"


class Bluetooth:
    def __init__(self, bus):
        self._bus = bus

    def available(self):
        if not self._bus.has_owner(NAME):
            return False
        try:
            return bool(self._bus.get_property(
                NAME, PATH, INTERFACE, "BluetoothHasAirplaneMode"))
        except DBusUnavailable:
            return False

    def get(self):
        return not self._bus.get_property(NAME, PATH, INTERFACE,
                                          "BluetoothAirplaneMode")

    def set(self, on):
        self._bus.set_property(NAME, PATH, INTERFACE, "BluetoothAirplaneMode",
                               GLib.Variant("b", not on))
