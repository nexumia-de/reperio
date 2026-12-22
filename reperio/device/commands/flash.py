"""`flash`: blink the torch ten times, half a second on and half a
second off, as FMD Android (commands/FlashCommand.kt at fmd-android
39b8e003); afterwards the torch is as before. Blocks for 10 s, or
until the caller sets `done`."""
import threading

BLINKS = 10
HALF_SECONDS = 0.5


class Flash:
    def __init__(self, torch, wait=threading.Event.wait):
        """`wait(done, seconds)` sleeps and answers whether `done` is set."""
        self._torch = torch
        self._wait = wait

    def available(self):
        if self._torch.available():
            return (True, "")
        return (False, "The phone has no torch that logind can switch.")

    def run(self, args, done=None):
        """`done` (threading.Event) ends this run once it is set, also
        when it was set before the run began."""
        done = done or threading.Event()
        before = self._torch.brightness()
        level = self._torch.max_brightness()
        try:
            for _ in range(BLINKS):
                if done.is_set():
                    break
                self._torch.set(level)
                if self._wait(done, HALF_SECONDS):
                    break
                self._torch.set(0)
                self._wait(done, HALF_SECONDS)
        finally:
            self._torch.set(before)
        return None
