"""The device client for the application: starts the Service for the
saved account, keeps the autostart entry in step, and logs out under
the loop's lock, so that no check runs beside it. With a session bus it also runs the Push
setting (device/wakeup/unifiedpush/push.py) and is the handler of the
UnifiedPush connector the application exports. While an account is set
up it runs the commands by SMS too, when the user turned them on
(device/sms/service.py), and checks for commands whenever the phone
wakes from suspend (platform/sleep.py). When the keyring cannot be asked
for the account's keys, `locked` says so and nothing runs until
start_saved() is called again. Listeners are called on the GLib main
loop whenever the state changes."""
import logging

from gi.repository import GLib

from phosh_toolkit import tasks
from phosh_toolkit.keyring import KeyringUnavailable
from phosh_toolkit.settings import app_dir

from reperio import APP_ID, app_id
from reperio.device.commands import defaults
from reperio.device.service import Service
from reperio.device.sms.service import SmsCommands
from reperio.device.wakeup.unifiedpush.push import Push
from reperio.device.state import State
from reperio.fmd.account import Account
from reperio.fmd.api import Api
from reperio.fmd.keys import KeyStore
from reperio.platform.sleep import SleepWatch
from reperio.setup import autostart
from reperio.setup import config as setup_config
from reperio.setup import push_config, sms_config
from reperio.setup.config import AccountConfig

log = logging.getLogger(__name__)


class Client:
    def __init__(self, store=None, keys=None, registry=None,
                 state_path=None, service_cls=Service, home=None,
                 bus=None, service_name=None, push_store=None,
                 push_cls=Push, ring_changed=None,
                 sms_store=None, sms_cls=SmsCommands,
                 sleep_cls=SleepWatch):
        self._store = store or setup_config.store()
        self.keys = keys or KeyStore()
        self._registry = registry
        self._state_path = state_path
        self._service_cls = service_cls
        self._home = home
        self._bus = bus
        self._service_name = service_name or app_id()
        self._push_store = push_store
        self._push_cls = push_cls
        self.ring_changed = ring_changed
        self._listeners = []
        self.service = None
        self.push = None
        self.config = None
        self.locked = False
        self._reading = None    # the read in flight, start_saved()
        self._waiting = []
        self._sms_store = sms_store
        self._sms_cls = sms_cls
        self._sms_config = None
        self._sms = None
        self._sleep_cls = sleep_cls
        self._sleep = None

    @property
    def needed(self):
        """Whether the process has to stay alive without a window."""
        return self.service is not None or self.locked

    @property
    def session_only(self):
        """Whether the running account is gone after a restart, because
        the keyring did not take its keys."""
        return self.service is not None and self.keys.session_only()

    def connect(self, listener):
        self._listeners.append(listener)
        return listener

    def disconnect(self, listener):
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _changed(self):
        GLib.idle_add(self._emit)

    def _emit(self):
        for listener in list(self._listeners):
            listener()
        return False

    # Start and stop

    def _read_saved(self):
        """(the saved account or None, whether the keyring that has its
        keys could not be asked). Blocks (keyring)."""
        config = self._store.load()
        if not config.complete:
            return None, False
        try:
            return (config if self.keys.available() else None), False
        except KeyringUnavailable as error:
            log.warning("the account's keys cannot be read: %s", error)
            return config, True

    def start(self, config):
        """Run the device client for `config` (idempotent)."""
        if self.service is not None:
            return
        self.config, self.locked = config, False
        account = Account(Api(config.server), config.username, self.keys)
        registry = self._registry or defaults.registry(
            app_id(),
            ring_changed=self._ring_changed)
        path = self._state_path or app_dir("data", APP_ID) / "device.json"
        self.service = self._service_cls(account, registry, State(path),
                                         notify=self._changed)
        self.service.start()
        self._sleep = self._sleep_cls(self.service.resumed)
        self._sleep.start()
        self._start_push(account)
        self._apply_sms(self.sms_config())
        if not autostart.enabled(self._home):
            self.enable_autostart()
        self._changed()

    def _start_push(self, account):
        if self._bus is None:
            return
        service = self.service

        def upload(url):
            with service.loop.lock:
                account.call(account.api.set_push_url, url)
        self.push = self._push_cls(
            self._bus, self._service_name, upload, service.wake,
            self._push_store or push_config.store(), notify=self._changed)
        service.after_check = self.push.sync
        self.push.start()

    # Commands by SMS

    def _sms_file(self):
        if self._sms_store is None:
            self._sms_store = sms_config.store()
        return self._sms_store

    def sms_config(self):
        """The setting; replaced, never changed in place."""
        if self._sms_config is None:
            self._sms_config = sms_config.load(self._sms_file())
        return self._sms_config

    def set_sms_config(self, config):
        """Save and apply; False (and a log line) when it cannot be
        saved: then nothing changes."""
        try:
            self._sms_file().save(config)
        except OSError as error:
            log.warning("the SMS setting could not be saved: %s",
                        type(error).__name__)
            return False
        self._sms_config = config
        self._apply_sms(config)
        self._changed()
        return True

    @property
    def sms_modem_present(self):
        """Whether there is a modem for SMS; None: not known, also while
        SMS commands are off."""
        return self._sms.modem_present if self._sms is not None else None

    def _apply_sms(self, config):
        if self._sms is not None and config.enabled:
            self._sms.update(config)
        elif self._sms is not None:
            self._stop_sms()
        elif config.enabled and self.service is not None:
            self._sms = self._sms_cls(self.service.commands, config,
                                      self._changed)
            self._sms.start()

    def _stop_sms(self):
        sms, self._sms = self._sms, None
        if sms is not None:
            sms.stop()

    def autostart_enabled(self):
        """Whether the app starts at login (the autostart entry exists)."""
        return autostart.enabled(self._home)

    def enable_autostart(self):
        """Write the autostart entry; False (and a log line) on failure."""
        if autostart.enable(self._home):
            return True
        log.warning("the autostart entry could not be written")
        return False

    def set_push_choice(self, choice):
        if self.push is not None:
            self.push.set_choice(choice)

    # The UnifiedPush connector's handler (main loop)

    def new_endpoint(self, token, endpoint):
        if self.push is not None:
            self.push.new_endpoint(token, endpoint)

    def unregistered(self, token):
        if self.push is not None:
            self.push.unregistered(token)

    def message(self, token):
        if self.push is not None:
            self.push.message(token)

    def start_saved(self, done=None):
        """Read the saved account in a worker and start when there is
        one; then done(config), None without an account. When the keyring
        could not be asked, `locked` is set and nothing starts until the
        next call. Every read of a locked keyring opens its password
        prompt, so call this only when the user asked for it (or once at
        start), never on a timer; calls during a read share it."""
        if self.service is not None:
            if done:
                GLib.idle_add(lambda: done(self.config) and False,
                              priority=GLib.PRIORITY_DEFAULT)
            return
        if done:
            self._waiting.append(done)
        if self._reading is not None:
            return
        token = self._reading = object()
        tasks.run(self._read_saved,
                  lambda result, _error: self._saved_read(token, result))

    def _saved_read(self, token, result):
        if token is not self._reading:
            return  # signed out meanwhile
        self._reading = None
        config, locked = result or (None, False)
        if self.service is None:
            if config is not None and not locked:
                self.start(config)
            else:
                self.config, self.locked = config, locked
                self._changed()
        waiting, self._waiting = self._waiting, []
        for done in waiting:
            done(self.config)

    def log_out(self, done=None):
        """Stop, remove the autostart entry, forget the account here and
        revoke its session on the server (worker thread)."""
        service, self.service = self.service, None
        push, self.push = self.push, None
        config, self.config = self.config, None
        self.locked = False
        self._reading, self._waiting = None, []
        self._stop_sms()
        sleep, self._sleep = self._sleep, None
        if sleep is not None:
            sleep.stop()
        autostart.disable(self._home)
        try:
            self._store.save(AccountConfig())
        except OSError as error:
            # Go on: without its keys the saved account is none.
            log.warning("the account file could not be emptied: %s",
                        type(error).__name__)

        def work():
            if service is not None:
                service.stop()
                if push is not None:
                    push.forget()
                with service.loop.lock:
                    service.account.logout()
            elif config is not None:
                Account(Api(config.server), config.username,
                        self.keys).logout()
            else:
                self.keys.clear()
        tasks.run(work, lambda *_: (done and done(), self._emit()))

    def delete_account(self, done):
        """Delete the account on the server and then, like log_out(),
        everything here; done(error) on the main loop, error None when it
        worked. Until the server has agreed nothing changes: after an
        error this phone can be found as before. While the keyring is
        locked (`locked`) the error is KeyringUnavailable."""
        service = self.service

        def work():
            if service is None:
                raise KeyringUnavailable("no keys to sign in with")
            with service.loop.lock:
                service.account.delete()

        def finished(_result, error):
            if error is None:
                self.log_out()
            done(error)
        tasks.run(work, finished)

    def _ring_changed(self, ringing):
        if self.ring_changed is not None:
            self.ring_changed(ringing)

    def stop_ring(self):
        """End a ring command early (worker thread: it calls D-Bus)."""
        ring = self.service and self.service.commands.get("ring")
        if ring is not None:
            tasks.run(ring.stop, lambda *_: None)

    def check_now(self, done=None):
        if self.service is not None:
            tasks.run(self.service.check_now, lambda *_: done and done())
