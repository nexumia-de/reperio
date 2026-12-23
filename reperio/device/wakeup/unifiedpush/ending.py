"""Ending UnifiedPush registrations nobody uses any more: after Sign Out
and after a change of the Push setting. A distributor that is not on the
bus then (KUnifiedPush cannot be started over D-Bus and is restarted
after network changes on the owner's phone) keeps its registration, so
push.json remembers it (PushConfig.ending) until Unregister worked.

`Endings` tries again, at start and when that distributor is back, also
without an account; so it belongs to the client, not to Push."""
import logging
import threading

from gi.repository import Gio

from reperio.device.wakeup.unifiedpush import distributor
from reperio.device.wakeup.unifiedpush.distributor import DistributorError

log = logging.getLogger(__name__)


def end(bus, store, name, token):
    """Unregister one registration `store` (a PushStore) lists as ending
    and forget it when that worked (blocks). Distributor1 need not
    reply: there a call without an error counts."""
    try:
        distributor.unregister(bus, name, token)
    except DistributorError as error:
        log.info("unregistering failed, will try again: %s", error)
        return
    try:
        store.ended(name, token)
    except OSError as error:
        # Tried again later; a token the distributor no longer knows
        # does no harm.
        log.warning("the push file could not be saved: %s",
                    type(error).__name__)


class Endings:
    def __init__(self, bus, store, notify=None):
        """`bus` a Gio.DBusConnection to the session bus, `store` the
        PushStore, `notify()` is called from any thread when `busy`
        ended."""
        self._bus = bus
        self._store = store
        self._notify = notify or (lambda: None)
        self._work = threading.Lock()      # one run at a time
        self._count = threading.Lock()     # _runs
        self._runs = 0
        self._watch = 0

    @property
    def busy(self):
        """Whether a try is running; the process should wait for it."""
        return self._runs > 0

    def start(self):
        """Try all now and each again when its distributor is back
        (idempotent)."""
        if self._watch:
            return
        self._watch = self._bus.signal_subscribe(
            "org.freedesktop.DBus", "org.freedesktop.DBus",
            "NameOwnerChanged", "/org/freedesktop/DBus",
            distributor.PREFIX.rstrip("."),
            Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, self._name_changed)
        self._try()

    def _name_changed(self, _bus, _sender, _path, _interface, _signal,
                      params):
        name, _old, new = params.unpack()
        if new:
            self._try(name)

    def _try(self, only=None):
        """End what is left, of the distributor `only` if given, in a
        thread of its own."""
        if not self._left(only):
            return
        with self._count:
            self._runs += 1
        threading.Thread(target=self._run, args=(only,),
                         name="reperio-push-end", daemon=True).start()

    def _left(self, only):
        return [(name, token) for name, token in self._store.load().ending
                if only in (None, name)]

    def _run(self, only):
        try:
            with self._work:
                for name, token in self._left(only):
                    end(self._bus, self._store, name, token)
        finally:
            with self._count:
                self._runs -= 1
            self._notify()
