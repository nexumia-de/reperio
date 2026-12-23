"""The Push setting at work: registers with the chosen UnifiedPush
distributor, uploads the endpoint it gives as the account's FMD push
URL, and wakes the device client on every push (docs/linux-mapping.md,
"Wake-up"; as FMD Android's UnifiedPushService at fmd-android
39b8e003). Polling goes on in any case.

- "auto" (default): the distributor already registered with while it is
  on the bus, else $UNIFIEDPUSH_DISTRIBUTOR or the first one found;
  none: polling only, push URL "".
- a distributor's bus name: that one, also while it is not running.
- "off": no registration, push URL "".

A distributor that leaves the bus (KUnifiedPush is restarted after
network changes on the owner's phone) keeps its registration; when it
is back, Register runs again with the same token. After the distributor
says Unregistered, Reperio does not register again until the setting
changes or the app starts again. A registration given up while its
distributor is away stays in the push file until ending.py could end it.

Blocking work (D-Bus calls, the upload) runs one at a time in short
threads; the connector methods come on the main loop and only change
state or start such a thread. `notify` is called on every change, from
any thread."""
import logging
import os
import threading
import uuid
from urllib.parse import urlsplit

from gi.repository import Gio

from reperio.device.wakeup.unifiedpush import distributor, ending, summary
from reperio.device.wakeup.unifiedpush.distributor import DistributorError
from reperio.setup.push_config import AUTOMATIC, OFF

log = logging.getLogger(__name__)

DESCRIPTION = "Find My Device: commands from the web interface"


class Push:
    def __init__(self, bus, service_name, upload, wake, store, notify=None,
                 environ=None, spawn=None):
        """`bus` a Gio.DBusConnection to the session bus, `service_name`
        the bus name the app owns, `upload(url)` sets the FMD push URL
        (blocks, raises on failure), `wake()` asks for a check now,
        `store` a PushStore."""
        self._bus = bus
        self._service_name = service_name
        self._upload_url = upload
        self._wake = wake
        self._store = store
        self._notify = notify or (lambda: None)
        self._environ = os.environ if environ is None else environ
        self._spawn = spawn or _thread
        self._config = store.load()
        self._lock = threading.RLock()     # the fields below
        self._work = threading.Lock()      # one blocking job at a time
        self.distributors = None           # bus names; None: not looked yet
        self._refused = ""                 # reason of a failed Register
        self._dropped = False              # the distributor unregistered us
        self._uploaded = None              # push URL sent in this process
        self._upload_failed = False
        self._watch = 0
        self._stopped = False

    # Life

    def start(self):
        """Look for distributors, register, and follow distributors that
        come and go on the bus."""
        if self._bus is not None and not self._watch:
            self._watch = self._bus.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus",
                "NameOwnerChanged", "/org/freedesktop/DBus",
                distributor.PREFIX.rstrip("."),
                Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE,
                self._name_changed)
        self._spawn(self._apply)

    def stop(self):
        self._stopped = True
        if self._watch:
            self._bus.signal_unsubscribe(self._watch)
            self._watch = 0

    def forget(self):
        """At log out (blocks, worker thread): unregister, clear the push
        URL on the server, forget token and endpoint; the choice stays."""
        self.stop()
        with self._work:
            self._unregister_current()
            self._save()
            self._upload()

    def forget_here(self):
        """forget() without the server, for a log out without the
        account's keys; needs no start() before. The server keeps the
        push URL, which leads nowhere once the distributor ended it."""
        self.stop()
        with self._work:
            self._unregister_current()
            self._save()

    # The setting

    @property
    def choice(self):
        return self._config.choice

    def set_choice(self, choice):
        if choice not in (AUTOMATIC, OFF) and \
                not distributor.is_distributor(choice):
            raise ValueError("unknown push choice")
        with self._lock:
            if choice == self._config.choice and not self._dropped:
                return
            self._config.choice = choice
            self._dropped = False
            self._refused = ""
            self._save()
        self._notify()
        self._spawn(self._apply)

    def choices(self):
        """[(choice, label)] for the setting: Automatic, each distributor
        found (and the chosen one, also when it is not running), Off."""
        with self._lock:
            names = set(self.distributors or ())
            if distributor.is_distributor(self._config.choice):
                names.add(self._config.choice)
        return ([(AUTOMATIC, "Automatic")]
                + [(n, distributor.readable_name(n)) for n in sorted(names)]
                + [(OFF, "Off")])

    def summary(self):
        """What the setting does now, for the preferences
        (unifiedpush/summary.py)."""
        with self._lock:
            config = self._config
            name = config.distributor
            if not name and distributor.is_distributor(config.choice):
                name = config.choice
            return summary.describe(
                choice_off=config.choice == OFF, name=name,
                running=name in (self.distributors or ()),
                looked=self.distributors is not None,
                endpoint=config.endpoint, refused=self._refused,
                dropped=self._dropped,
                uploaded=bool(config.endpoint)
                and self._uploaded == config.endpoint)

    # Called after each good check: retry a failed upload.

    def sync(self):
        with self._lock:
            wanted = self._wanted_url()
            pending = wanted is not None and wanted != self._uploaded
        if pending:
            self._spawn(self._upload_job)

    # The connector's handler (main loop)

    def new_endpoint(self, token, endpoint):
        with self._lock:
            if self._stopped or token != self._config.token:
                return
            self._config.endpoint = endpoint
            self._refused = ""
            self._save()
        log.info("new push endpoint on %s", urlsplit(endpoint).hostname)
        self._notify()
        self._spawn(self._upload_job)

    def unregistered(self, token):
        with self._lock:
            if self._stopped or token != self._config.token:
                return
            log.info("the distributor ended the push registration")
            self._config.token = ""
            self._config.endpoint = ""
            self._config.distributor = ""
            self._dropped = True
            self._save()
        self._notify()
        self._spawn(self._upload_job)

    def message(self, token):
        with self._lock:
            if self._stopped or token != self._config.token:
                return
        log.info("push message: checking for commands")
        self._wake()

    # Jobs (worker threads)

    def _name_changed(self, *_):
        if not self._stopped and not self._dropped:
            self._spawn(self._apply)

    def _apply(self):
        with self._work:
            if self._stopped or self._bus is None:
                return
            names = distributor.find(self._bus)
            with self._lock:
                self.distributors = names
                target = self._target(names)
                if self._dropped:
                    target = None
            if self._config.distributor and \
                    self._config.distributor != target:
                self._unregister_current()
            if target is None or target not in names:
                self._save()
                self._notify()
                self._upload()
                return
            with self._lock:
                if self._config.distributor != target or \
                        not self._config.token:
                    self._config.token = str(uuid.uuid4())
                    self._config.endpoint = ""
                self._config.distributor = target
                self._save()
                token = self._config.token
            try:
                reason = distributor.register(
                    self._bus, target, self._service_name, token,
                    DESCRIPTION)
            except DistributorError as error:
                log.warning("push registration failed: %s", error)
                reason = "NO_ANSWER"
            with self._lock:
                self._refused = reason
            if reason:
                log.warning("push registration refused: %s", reason)
            self._notify()
            self._upload()

    def _target(self, names):
        choice = self._config.choice
        if choice == OFF:
            return None
        if choice != AUTOMATIC:
            return choice
        current = self._config.distributor
        if current in names:
            return current
        chosen = distributor.choose(names, self._environ)
        if chosen is None and current:
            return current     # registered, not running now: keep it
        return chosen

    def _unregister_current(self):
        with self._lock:
            name, token = self._config.distributor, self._config.token
            if name and token:
                # Before the call: it may fail, or the app may end.
                self._write(self._store.retire)
            self._config.distributor = ""
            self._config.token = ""
            self._config.endpoint = ""
        if name and token:
            ending.end(self._bus, self._store, name, token)

    def _upload_job(self):
        with self._work:
            self._upload()

    def _wanted_url(self):
        """The push URL the server should have; None while a
        registration waits for its endpoint (nothing to send yet)."""
        config = self._config
        if config.choice == OFF or not config.distributor or self._dropped:
            return ""
        return config.endpoint or None

    def _upload(self):
        """Send the wanted push URL unless this process already did
        (caller holds _work)."""
        with self._lock:
            url = self._wanted_url()
            if url is None or url == self._uploaded:
                return
        try:
            self._upload_url(url)
        except Exception as error:
            log.warning("setting the push URL failed: %s",
                        type(error).__name__)
            with self._lock:
                self._upload_failed = True
            self._notify()
            return
        with self._lock:
            self._uploaded = url
            self._upload_failed = False
        log.info("push URL %s on the server", "set" if url else "cleared")
        self._notify()

    def _save(self):
        self._write(self._store.save)

    def _write(self, write):
        try:
            write(self._config)
        except OSError as error:
            log.warning("the push setting could not be saved: %s",
                        type(error).__name__)


def _thread(job):
    threading.Thread(target=job, name="reperio-push", daemon=True).start()
