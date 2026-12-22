"""The phone's SMS through ModemManager on the system bus
(docs/linux-mapping.md, "SMS transport"): hands on every received SMS,
those still on a modem at the start included, and sends. It never
deletes one: they belong to the messaging app. Without ModemManager it
waits until there is one. start() and stop() are for the main loop,
send() for a worker thread. No GTK."""
import logging

from gi.repository import Gio, GLib

from reperio.platform.dbus import Bus, DBusUnavailable
from reperio.platform.sms_reader import NAME, SMS, SmsReader

log = logging.getLogger(__name__)

PATH = "/org/freedesktop/ModemManager1"
MESSAGING = NAME + ".Modem.Messaging"
OBJECT_MANAGER = "org.freedesktop.DBus.ObjectManager"
TIMEOUT_MS = 5000
# The network's answer to a sent SMS can take a while, more so for one
# of several parts.
SEND_TIMEOUT_MS = 60_000


class SmsNotSent(OSError):
    """ModemManager refused or the network did not take it."""


class SmsModem:
    """`received(Sms)` is called on the main loop, `changed()` when
    `present` did: whether there is a modem that can do SMS, None as
    long as that is not known."""

    def __init__(self, received, changed=None, connection=None):
        self._received = received
        self._changed = changed or (lambda: None)
        self._connection = connection
        self._bus = None
        self._running = False
        self._watch = 0
        self._subscriptions = []
        self._modems = set()
        self._readers = {}   # SMS path -> SmsReader
        self._read = set()   # SMS paths already handed on or refused
        self.present = None

    # Start and stop

    def start(self):
        self._running = True
        if self._connection is not None:
            self._connected(self._connection)
        else:
            Gio.bus_get(Gio.BusType.SYSTEM, None, self._got_bus)

    def stop(self):
        self._running = False
        if self._watch:
            Gio.bus_unwatch_name(self._watch)
            self._watch = 0
        for subscription in self._subscriptions:
            self._connection.signal_unsubscribe(subscription)
        self._subscriptions = []
        self._forget()

    def _got_bus(self, _source, result):
        try:
            connection = Gio.bus_get_finish(result)
        except GLib.Error as error:
            log.warning("no SMS commands: the system bus cannot be reached "
                        "(%s)", error.domain)
            self._set_modems(set())
            return
        if self._running:
            self._connected(connection)

    def _connected(self, connection):
        self._connection = connection
        self._bus = Bus(Gio.BusType.SYSTEM, connection)
        for interface, signal, handler in (
                (MESSAGING, "Added", self._sms_added),
                (MESSAGING, "Deleted", self._sms_deleted),
                (OBJECT_MANAGER, "InterfacesAdded", self._modem_added),
                (OBJECT_MANAGER, "InterfacesRemoved", self._modem_removed)):
            self._subscriptions.append(connection.signal_subscribe(
                NAME, interface, signal, None, None,
                Gio.DBusSignalFlags.NONE, handler))
        self._watch = Gio.bus_watch_name_on_connection(
            connection, NAME, Gio.BusNameWatcherFlags.NONE,
            self._appeared, self._vanished)

    # Modems

    def _appeared(self, connection, _name, _owner):
        connection.call(
            NAME, PATH, OBJECT_MANAGER, "GetManagedObjects", None,
            GLib.VariantType("(a{oa{sa{sv}}})"),
            Gio.DBusCallFlags.NO_AUTO_START, TIMEOUT_MS, None, self._listed)

    def _vanished(self, *_):
        # Object paths start again at 0 with the next ModemManager.
        self._forget()
        self._set_modems(set())

    def _listed(self, connection, result):
        try:
            objects = connection.call_finish(result).unpack()[0]
        except GLib.Error as error:
            log.warning("the modems could not be listed: %s",
                        Gio.dbus_error_get_remote_error(error)
                        or "no answer")
            objects = {}
        if self._running:
            modems = {path for path, interfaces in objects.items()
                      if MESSAGING in interfaces}
            self._set_modems(self._modems | modems)
            for path in modems:
                self._read_waiting(path, objects[path][MESSAGING])

    def _modem_added(self, _connection, _sender, _path, _interface, _signal,
                     parameters):
        path, interfaces = parameters.unpack()
        if MESSAGING in interfaces:
            self._set_modems(self._modems | {path})
            self._read_waiting(path, interfaces[MESSAGING])

    def _modem_removed(self, _connection, _sender, _path, _interface,
                       _signal, parameters):
        path, interfaces = parameters.unpack()
        if MESSAGING in interfaces:
            self._set_modems(self._modems - {path})

    def _set_modems(self, modems):
        self._modems = modems
        if self.present != bool(modems):
            self.present = bool(modems)
            self._changed()

    # Received SMS

    def _read_waiting(self, modem, messaging):
        for path in messaging.get("Messages", ()):
            self._read_one(modem, path, live=False)

    def _sms_added(self, _connection, _sender, modem, _interface, _signal,
                   parameters):
        path, received = parameters.unpack()
        if received:  # not one that an app on this phone writes
            self._read_one(modem, path, live=True)

    def _sms_deleted(self, _connection, _sender, _modem, _interface, _signal,
                     parameters):
        path = parameters.unpack()[0]
        reader = self._readers.get(path)
        if reader is not None:
            reader.deleted()
        self._read.discard(path)

    def _read_one(self, modem, path, live):
        if path in self._read:
            return
        self._read.add(path)

        def done(sms):
            self._readers.pop(path, None)
            if sms is not None:
                self._received(sms)
        self._readers[path] = SmsReader(self._connection, modem, path, live,
                                        done)

    def _forget(self):
        for reader in self._readers.values():
            reader.close()
        self._readers = {}
        self._read = set()

    # Sending

    def send(self, modem, number, text):
        """Blocks until the network has it; SmsNotSent otherwise."""
        if self._bus is None:
            raise SmsNotSent("not connected")
        properties = {"number": GLib.Variant("s", number),
                      "text": GLib.Variant("s", text)}
        try:
            path = self._bus.call(NAME, modem, MESSAGING, "Create",
                                  GLib.Variant("(a{sv})", (properties,)))[0]
            self._bus.call(NAME, path, SMS, "Send",
                           timeout_ms=SEND_TIMEOUT_MS)
        except DBusUnavailable as error:
            # Its message may carry the number, its name does not.
            log.warning("ModemManager did not send an SMS: %s",
                        error.name or "no answer")
            raise SmsNotSent("not sent") from None
