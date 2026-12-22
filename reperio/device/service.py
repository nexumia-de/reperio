"""The running device client of one account: the Loop, the Poller
thread that wakes it, and after each check the server's messages
(issue #33). Keeps what the state page shows: last contact, last
problem, the messages. Blocking parts run in threads; `notify` is
called on every change, from those threads. No GTK."""
import logging
import threading
import time

from reperio.device.loop import Loop
from reperio.device.wakeup import CheckFailed
from reperio.device.wakeup.poll import INTERVAL, Poller
from reperio.fmd.errors import ApiError

log = logging.getLogger(__name__)

# Server message codes (FMD Server user/messages.go at 294e4953).
MESSAGE_ACCOUNT_LOCKED = 2


class Service:
    def __init__(self, account, commands, state, notify=None,
                 interval=INTERVAL, clock=time.time):
        self.account = account
        self.commands = commands
        self.loop = Loop(account, commands, state)
        self._notify = notify or (lambda: None)
        self._clock = clock
        self._poller = Poller(self._check, interval=interval)
        self._stop = threading.Event()
        self._thread = None
        self._waking = threading.Lock()
        self._wake_running = False
        self._wake_again = False
        # Called after each good check (the push URL retries its upload).
        self.after_check = None
        self.last_contact = None   # unix seconds of the last good check
        self.problem = ""          # why the last check failed, or ""
        self.messages = []         # [(unix ms, code, text)], newest last

    @property
    def running(self):
        return self._thread is not None and not self._stop.is_set()

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._poller.run, args=(self._stop,),
            name="reperio-poller", daemon=True)
        self._thread.start()

    def stop(self):
        """Stops polling and the commands' background work; a cycle in
        progress ends on its own (the thread is a daemon, nothing waits
        for it)."""
        self._stop.set()
        self.loop.stop()

    def check_now(self):
        """One check outside the schedule (blocks: call from a worker)."""
        try:
            self._check()
        except CheckFailed:
            pass

    def wake(self):
        """A check now in a thread of its own, e.g. after a push. A wake
        during that check runs one more check after it, so a command
        posted meanwhile is not left for the next poll."""
        if self._stop.is_set():
            return
        with self._waking:
            if self._wake_running:
                self._wake_again = True
                return
            self._wake_running = True
        threading.Thread(target=self._wake_run, name="reperio-wake",
                         daemon=True).start()

    def _wake_run(self):
        while True:
            self.check_now()
            with self._waking:
                if not self._wake_again or self._stop.is_set():
                    self._wake_running = False
                    self._wake_again = False
                    return
                self._wake_again = False

    # One check

    def _check(self):
        try:
            self.loop.check_now()
        except CheckFailed:
            self.problem = "The server could not be reached."
            self._notify()
            raise
        self.last_contact = self._clock()
        self.problem = ""
        self._read_messages()
        self._notify()
        if self.after_check is not None:
            self.after_check()

    def _read_messages(self):
        """Keep the server's messages and delete them there, as FMD
        Android does (ServerCommandDownloader.kt onMessageResponse at
        fmd-android 39b8e003). A failure here is not a failed check."""
        try:
            entries = self.account.call(self.account.api.get_messages)
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                self.messages.append((entry.get("unixMillis") or 0,
                                      entry.get("code"),
                                      str(entry.get("text") or "")))
                log.info("server message, code %s", entry.get("code"))
                if entry.get("uuid"):
                    self.account.call(self.account.api.delete_message,
                                      entry["uuid"])
        except (ApiError, OSError) as error:
            log.warning("reading server messages failed: %s",
                        type(error).__name__)
        self.messages = self.messages[-20:]
