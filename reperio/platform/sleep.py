"""Notices that the phone woke from suspend: logind's PrepareForSleep
signal on the system bus (docs/linux-mapping.md, "Suspend"). It only
listens; it neither keeps the phone awake nor wakes it. start() and
stop() are for the main loop. No GTK."""
import logging
import time

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)

NAME = "org.freedesktop.login1"
PATH = "/org/freedesktop/login1"
MANAGER = NAME + ".Manager"


def suspended_seconds():
    """How long the phone was suspended since boot: only CLOCK_BOOTTIME
    goes on during suspend."""
    return (time.clock_gettime(time.CLOCK_BOOTTIME)
            - time.clock_gettime(time.CLOCK_MONOTONIC))


class SleepWatch:
    """`resumed(slept)` is called on the main loop each time the phone
    is awake again; `slept` is the seconds it was suspended, about 0
    when the suspend did not come about."""

    def __init__(self, resumed, connection=None, suspended=suspended_seconds):
        self._resumed = resumed
        self._connection = connection
        self._suspended = suspended
        self._running = False
        self._subscription = 0
        self._before = 0.0

    def start(self):
        self._running = True
        self._before = self._suspended()
        if self._connection is not None:
            self._connected(self._connection)
        else:
            Gio.bus_get(Gio.BusType.SYSTEM, None, self._got_bus)

    def stop(self):
        self._running = False
        if self._subscription:
            self._connection.signal_unsubscribe(self._subscription)
            self._subscription = 0

    def _got_bus(self, _source, result):
        try:
            connection = Gio.bus_get_finish(result)
        except GLib.Error as error:
            log.warning("waking from suspend will not be noticed: the "
                        "system bus cannot be reached (%s)", error.domain)
            return
        if self._running:
            self._connected(connection)

    def _connected(self, connection):
        self._connection = connection
        self._subscription = connection.signal_subscribe(
            NAME, MANAGER, "PrepareForSleep", PATH, None,
            Gio.DBusSignalFlags.NONE, self._prepare_for_sleep)

    def _prepare_for_sleep(self, _conn, _sender, _path, _interface, _signal,
                           args):
        if not self._running or args.unpack() != (False,):
            return  # True: about to suspend
        total = self._suspended()
        slept, self._before = max(0.0, total - self._before), total
        self._resumed(slept)
