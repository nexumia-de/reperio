"""Synchronous D-Bus calls for the worker thread the device loop runs in
(Gio's sync calls are safe there). Every error of the bus becomes
DBusUnavailable, so a command never shows a D-Bus message to the user."""
from gi.repository import Gio, GLib

TIMEOUT_MS = 5000


class DBusUnavailable(Exception):
    """The service is not there, refused, or did not answer. `name` is
    the D-Bus error name, None without an answer."""

    def __init__(self, message="", name=None):
        super().__init__(message)
        self.name = name


class Bus:
    """One bus (Gio.BusType.SESSION or SYSTEM), connected on first use,
    or an open `connection`."""

    def __init__(self, bus_type, connection=None):
        self._type = bus_type
        self._connection = connection

    def _get(self):
        if self._connection is None:
            try:
                self._connection = Gio.bus_get_sync(self._type, None)
            except GLib.Error as error:
                raise DBusUnavailable(error.message) from None
        return self._connection

    def has_owner(self, name):
        """Whether `name` is on the bus now (inside the Flatpak only names
        the manifest lets the app see)."""
        try:
            reply = self.call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "NameHasOwner",
                              GLib.Variant("(s)", (name,)))
        except DBusUnavailable:
            return False
        return bool(reply[0])

    def can_reach(self, name):
        """Whether `name` is on the bus now or can be started by a call
        (a D-Bus activatable service such as dconf)."""
        if self.has_owner(name):
            return True
        try:
            reply = self.call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "ListActivatableNames")
        except DBusUnavailable:
            return False
        return name in reply[0]

    def call(self, name, path, interface, method, args=None,
             timeout_ms=TIMEOUT_MS):
        """The reply unpacked to Python values (a tuple)."""
        try:
            reply = self._get().call_sync(
                name, path, interface, method, args, None,
                Gio.DBusCallFlags.NONE, timeout_ms, None)
        except GLib.Error as error:
            raise DBusUnavailable(
                error.message,
                Gio.dbus_error_get_remote_error(error)) from None
        return reply.unpack() if reply is not None else ()

    def get_property(self, name, path, interface, prop):
        return self.call(name, path, "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", (interface, prop)))[0]

    def set_property(self, name, path, interface, prop, value):
        """`value` is a GLib.Variant of the property's type."""
        self.call(name, path, "org.freedesktop.DBus.Properties", "Set",
                  GLib.Variant("(ssv)", (interface, prop, value)))


def session():
    return Bus(Gio.BusType.SESSION)


def system():
    return Bus(Gio.BusType.SYSTEM)
