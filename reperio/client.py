"""The device client for the application: starts the Service for the
saved account, keeps the autostart entry in step, and logs out under
the loop's lock, so that no check runs beside it. With a session bus it also runs the Push
setting (device/wakeup/unifiedpush/push.py) and is the handler of the
UnifiedPush connector the application exports, ends registrations left
from earlier (unifiedpush/ending.py, also without an account), and it
checks for commands whenever the phone wakes from suspend
(platform/sleep.py). Commands by SMS (sms_runner.py) run when the user
turned them on, with or without an account and before the keyring is
asked. When the keyring cannot be asked for the account's keys, `locked` says so and nothing runs until
start_saved() is called again. Listeners are called on the GLib main
loop whenever the state changes."""
import logging
from concurrent import futures

from gi.repository import GLib

from phosh_toolkit import tasks
from phosh_toolkit.keyring import KeyringUnavailable
from phosh_toolkit.settings import app_dir

from reperio import APP_ID, app_id
from reperio.device.commands import defaults
from reperio.device.service import Service
from reperio.device.sms.service import SmsCommands
from reperio.device.wakeup.unifiedpush.ending import Endings
from reperio.device.wakeup.unifiedpush.push import Push
from reperio.device.state import State
from reperio.fmd.account import Account
from reperio.fmd.api import Api
from reperio.fmd.errors import Cancelled
from reperio.fmd.keys import KeyStore
from reperio.platform.sleep import SleepWatch
from reperio.setup import autostart, connect
from reperio.setup import config as setup_config
from reperio.setup import push_config
from reperio.setup.saved import SavedAccount
from reperio.sms_runner import SmsRunner

log = logging.getLogger(__name__)

LEFT_CHECK = 0.2    # seconds between looks whether a sign-in was given up


class Client:
    def __init__(self, store=None, keys=None, registry=None,
                 state_path=None, service_cls=Service, home=None,
                 bus=None, service_name=None, push_store=None,
                 push_cls=Push, ring_changed=None,
                 sms_store=None, sms_cls=SmsCommands,
                 sleep_cls=SleepWatch):
        self.keys = keys or KeyStore()
        self._saved = SavedAccount(store or setup_config.store(), self.keys)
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
        self._endings = None    # with a bus, from start_saved() on
        self.config = None
        self.locked = False
        self._reading = None    # the read in flight, start_saved()
        self._waiting = []
        # Keys of an account that was signed out may still be in the
        # keyring: the user can have them removed, remove_left_keys().
        self.keys_left = False
        self._clearing = 0      # calls of _clear_keys() not finished
        self._sign_outs = ()    # their futures
        self._sms = SmsRunner(lambda: self.commands, self._changed,
                              sms_store, sms_cls)
        self._sleep_cls = sleep_cls
        self._sleep = None

    @property
    def needed(self):
        """Whether the process has to stay alive without a window."""
        return (self.service is not None or self.locked
                or self._reading is not None or self._sms.active
                or (self._endings is not None and self._endings.busy))

    @property
    def commands(self):
        """The command registry, one for the server and SMS."""
        if self._registry is None:
            self._registry = defaults.registry(
                app_id(), ring_changed=self._ring_changed)
        return self._registry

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

    def set_up(self, config):
        """Save the account sign_in() was called for and run it. Raises
        OSError when it cannot be saved: then nothing runs."""
        self._saved.save(config)
        self.start(config)

    def start(self, config):
        """Run the device client for `config` (idempotent)."""
        if self.service is not None:
            return
        self.config, self.locked = config, False
        self.keys_left = False      # nothing to remove beside new keys
        account = Account(Api(config.server), config.username, self.keys)
        path = self._state_path or app_dir("data", APP_ID) / "device.json"
        self.service = self._service_cls(account, self.commands,
                                         State(path),
                                         notify=self._changed)
        self.service.start()
        self._sleep = self._sleep_cls(self.service.resumed)
        self._sleep.start()
        self._start_push(account)
        self._sms.apply()
        self._keep_autostart()
        self._changed()

    def _start_push(self, account):
        if self._bus is None:
            return
        service = self.service

        def upload(url):
            with service.loop.lock:
                account.call(account.api.set_push_url, url)
        self.push = self._make_push(upload, service.wake)
        service.after_check = self.push.sync
        self.push.start()

    def _make_push(self, upload, wake):
        return self._push_cls(
            self._bus, self._service_name, upload, wake,
            self._push_file(), notify=self._changed)

    def _push_file(self):
        return self._push_store or push_config.store()

    def _start_endings(self):
        """End registrations an earlier Sign Out or change of the Push
        setting could not end; needs no account."""
        if self._bus is not None and self._endings is None:
            self._endings = Endings(self._bus, self._push_file(),
                                    notify=self._changed)
            self._endings.start()

    # Commands by SMS

    def sms_config(self):
        """The setting; replaced, never changed in place."""
        return self._sms.config

    def set_sms_config(self, config):
        """Save and apply; False when it cannot be saved: then nothing
        changes. Without an account the app starts at login only while
        somebody may send commands by SMS."""
        if not self._sms.save(config):
            return False
        if self._sms.active:
            self._keep_autostart()
        elif self.config is None and self._reading is None:
            autostart.disable(self._home)
        self._changed()
        return True

    @property
    def sms_modem_present(self):
        """Whether there is a modem for SMS; None: not known, also while
        SMS commands are off."""
        return self._sms.modem_present

    @property
    def sms_reachable(self):
        """Whether a command by SMS reaches this phone; None: not known
        yet."""
        return self._sms.reachable

    # Autostart

    def _keep_autostart(self):
        if not autostart.enabled(self._home):
            self.enable_autostart()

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
        """Start the commands by SMS, which need neither account nor
        keyring; then read the saved account in a worker and start when
        there is one; then done(config), None without an account. When the keyring
        could not be asked, `locked` is set and nothing starts until the
        next call. Every read of a locked keyring opens its password
        prompt, so call this only when the user asked for it (or once at
        start), never on a timer; calls during a read share it."""
        self._start_endings()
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
        self._sms.apply()
        if self._sms.active:
            self._keep_autostart()
            self._changed()
        tasks.run(self._saved.read,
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
                self._check_left()
                self._changed()
        waiting, self._waiting = self._waiting, []
        for done in waiting:
            done(self.config)

    def sign_in(self, left, *args):
        """connect.connect() with the client's own keys: those the
        keyring refuses are only in that object's memory. Blocks (worker
        thread), first until a Sign Out still running is over: it would
        remove the new keys and use them for the old account (issue
        #101). That can take as long as the keyring's password prompt
        stays open; when `left` (a threading.Event) is set meanwhile,
        because nobody waits for the result any more, it raises
        Cancelled and frees the worker, one of a few."""
        waiting = self._sign_outs
        while waiting and not left.is_set():
            waiting = futures.wait(waiting, timeout=LEFT_CHECK).not_done
        if left.is_set():
            raise Cancelled("the form was left")
        return connect.connect(*args, keys=self.keys)

    def log_out(self, done=None):
        """Stop, forget the account here and revoke its session on the
        server (worker thread). Commands by SMS go on; without them the
        autostart entry is removed. When nothing ran (locked keyring),
        the push registration of an earlier run is ended too. When the
        keyring keeps the keys, `keys_left` says so before done()."""
        service, self.service = self.service, None
        push, self.push = self.push, None
        config, self.config = self.config, None
        self.locked = self.keys_left = False
        self._reading, self._waiting = None, []
        sleep, self._sleep = self._sleep, None
        if sleep is not None:
            sleep.stop()
        if not self._sms.active:
            autostart.disable(self._home)
        # Keys the keyring never took cannot be left there.
        in_keyring = self._saved.in_keyring
        self._saved.forget(keys_left=in_keyring)    # until they are gone

        saved_push = None
        if service is None and self._bus is not None:
            saved_push = self._make_push(None, None)

        def work():
            if saved_push is not None:
                # First: removing the keys may wait for a password prompt.
                saved_push.forget_here()
            if service is not None:
                service.stop()
                if push is not None:
                    push.forget()
                with service.loop.lock:
                    gone = service.account.logout()
            elif config is not None:
                gone = Account(Api(config.server), config.username,
                               self.keys).logout()
            else:
                gone = self.keys.clear()
            self._saved.forget(keys_left=in_keyring and not gone)
        self._clear_keys(work, done)

    def _clear_keys(self, work, done):
        """Run work(), which removes keys, in a worker; then done(). A
        sign-in waits for it."""
        def finished(*_):
            self._clearing -= 1
            self._check_left()
            if done:
                done()
            self._emit()
        self._clearing += 1
        running = tasks.run(work, finished)
        self._sign_outs = (*(f for f in self._sign_outs if not f.done()),
                           running)

    def _check_left(self):
        # While keys are being removed the file says "left" already.
        if not self._clearing and self.config is None:
            self.keys_left = self._saved.keys_left

    def remove_left_keys(self, done):
        """Remove the keys an earlier Sign Out had to leave in the
        keyring, then done(whether they are gone). Opens the password
        prompt of a locked keyring, so only when the user asks."""
        self._clear_keys(self._saved.remove_left,
                         lambda: done(not self.keys_left))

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
        ring = self.commands.get("ring")
        if ring is not None:
            tasks.run(ring.stop, lambda *_: None)

    def check_now(self, done=None):
        if self.service is not None:
            tasks.run(self.service.check_now, lambda *_: done and done())
