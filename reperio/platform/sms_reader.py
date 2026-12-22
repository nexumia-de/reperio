"""Reads one received SMS from ModemManager
(org.freedesktop.ModemManager1.Sms on the system bus) before the
messaging app takes it: Chatty stores a received SMS and deletes it from
the modem a few D-Bus round trips later (docs/linux-mapping.md, "SMS
transport"). So all properties are asked for with one GetAll at once,
and an SMS that is not there any more is no error. A long SMS arrives in
parts; its object says so (`receiving`) and is followed until it is
whole. Main loop only, nothing blocks. No GTK."""
import logging
from dataclasses import dataclass, field
from datetime import datetime

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)

NAME = "org.freedesktop.ModemManager1"
SMS = NAME + ".Sms"
PROPERTIES = "org.freedesktop.DBus.Properties"
TIMEOUT_MS = 5000

# ModemManager-enums.h (1.23.4): MMSmsState and MMSmsPduType.
STATE_RECEIVING = 2
STATE_RECEIVED = 3
PDU_DELIVER = 1
PDU_CDMA_DELIVER = 32

_GONE = ("org.freedesktop.DBus.Error.UnknownObject",
         "org.freedesktop.DBus.Error.UnknownMethod",
         "org.freedesktop.DBus.Error.UnknownInterface")


@dataclass(frozen=True)
class Sms:
    """`time` is when the network took the SMS (unix seconds), None when
    it does not say; `modem` the object path of the modem it came in on;
    `live` whether it arrived just now, not found on the modem."""
    number: str = field(repr=False)
    text: str = field(repr=False)
    time: float | None
    modem: str
    live: bool


def unix_time(text):
    """ModemManager's ISO 8601 time, such as 2026-12-22T14:03:00+01."""
    try:
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


class SmsReader:
    """`done(sms)` is called once, with None for what is no received
    text message; not after close()."""

    def __init__(self, connection, modem, path, live, done):
        self._connection = connection
        self._modem = modem
        self._path = path
        self._live = live
        self._done = done
        self._properties = {}
        self._asked_again = False
        self._closed = False
        self._announced = GLib.get_monotonic_time()
        # Before the question, so that no change is missed.
        self._subscription = connection.signal_subscribe(
            NAME, PROPERTIES, "PropertiesChanged", path, SMS,
            Gio.DBusSignalFlags.NONE, self._changed)
        self._ask()

    def close(self):
        if not self._closed:
            self._closed = True
            self._connection.signal_unsubscribe(self._subscription)

    def deleted(self):
        """The SMS left the modem; whether that was before it was read
        is what the log tells."""
        if not self._closed:
            log.warning("an SMS was deleted after %d ms, before all of it "
                        "was read", self._elapsed())
            self._finish(None)

    def _ask(self):
        self._connection.call(
            NAME, self._path, PROPERTIES, "GetAll",
            GLib.Variant("(s)", (SMS,)), GLib.VariantType("(a{sv})"),
            Gio.DBusCallFlags.NO_AUTO_START, TIMEOUT_MS, None, self._got)

    def _got(self, connection, result):
        try:
            reply = connection.call_finish(result)
        except GLib.Error as error:
            if self._closed:
                return
            remote = Gio.dbus_error_get_remote_error(error)
            if remote in _GONE:
                log.warning("an SMS was gone after %d ms, before it could "
                            "be read", self._elapsed())
            else:
                log.warning("an SMS could not be read: %s",
                            remote or "no answer")
            self._finish(None)
            return
        if self._closed:
            return
        self._properties.update(reply.unpack()[0])
        if self._live and not self._asked_again:
            log.info("an SMS was read %d ms after it was announced",
                     self._elapsed())
        self._look()

    def _changed(self, _connection, _sender, _path, _interface, _signal,
                 parameters):
        if self._closed:
            return
        self._properties.update(parameters.unpack()[1])
        # Before the first answer the type of the SMS is not known yet.
        if "PduType" in self._properties:
            self._look()

    def _look(self):
        state = self._properties.get("State")
        if self._properties.get("PduType") not in (PDU_DELIVER,
                                                   PDU_CDMA_DELIVER):
            self._finish(None)  # sent from here, or a delivery report
        elif state == STATE_RECEIVED:
            self._whole()
        elif state != STATE_RECEIVING:
            self._finish(None)

    def _whole(self):
        number = self._properties.get("Number")
        text = self._properties.get("Text")
        if number and text:
            self._finish(Sms(number, text,
                             unix_time(self._properties.get("Timestamp")),
                             self._modem, self._live))
        elif self._asked_again:
            self._finish(None)  # data, not text
        else:
            self._asked_again = True
            self._ask()

    def _finish(self, sms):
        self.close()
        self._done(sms)

    def _elapsed(self):
        return (GLib.get_monotonic_time() - self._announced) // 1000
