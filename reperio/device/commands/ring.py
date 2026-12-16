"""`ring [long|<seconds>]`: ring loudly through feedbackd; 30 s, `long`
3 min, a number of seconds up to 5 min, as FMD Android
(commands/RingCommand.kt at fmd-android 39b8e003). While it rings the
output is unmuted and at full volume (reperio/platform/volume.py);
afterwards the old volume comes back. Returns at once; stop() ends it
early. `on_change(ringing)` is told when ringing starts and ends, from
whichever thread that happens in, under the lock so the order holds;
it must not block (the notification with Stop Ringing,
reperio/platform/ring_notice.py)."""
import threading

DEFAULT_SECONDS = 30
LONG_SECONDS = 3 * 60
MAX_SECONDS = 5 * 60
# feedbackd needs a moment to end the sound after its timeout.
RESTORE_GRACE = 2


class Ring:
    def __init__(self, feedback, volume=None, timer=threading.Timer,
                 on_change=None):
        self._feedback = feedback
        self._on_change = on_change or (lambda ringing: None)
        self._volume = volume
        self._timer_cls = timer
        self._event = None
        self._timer = None
        self._lock = threading.Lock()

    def available(self):
        if self._feedback.available():
            return (True, "")
        return (False, "The phone's feedback service (feedbackd) is not "
                       "running.")

    def run(self, args):
        secs = seconds(args)
        with self._lock:
            self._cancel_timer()
            if self._volume is not None:
                self._volume.raise_full()
            self._event = self._feedback.trigger(secs)
            self._timer = self._timer_cls(secs + RESTORE_GRACE, self._ended)
            self._timer.daemon = True
            self._timer.start()
            self._on_change(True)
        return None

    def stop(self):
        with self._lock:
            self._cancel_timer()
            event, self._event = self._event, None
            try:
                if event is not None:
                    self._feedback.stop(event)
            finally:
                self._restore()
                self._on_change(False)

    def _ended(self):
        with self._lock:
            self._timer = None
            self._event = None
            self._restore()
            self._on_change(False)

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _restore(self):
        if self._volume is not None:
            self._volume.restore()


def seconds(args):
    if not args:
        return DEFAULT_SECONDS
    if args[0] == "long":
        return LONG_SECONDS
    return max(1, min(int(args[0]), MAX_SECONDS))
