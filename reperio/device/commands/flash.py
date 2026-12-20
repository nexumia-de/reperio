"""`flash`: blink the torch ten times, half a second on and half a
second off, as FMD Android (commands/FlashCommand.kt at fmd-android
39b8e003); afterwards the torch is as before. Blocks for 10 s, or
until stop() is called from another thread."""
import threading

BLINKS = 10
HALF_SECONDS = 0.5


class Flash:
    def __init__(self, torch, wait=None):
        """`wait(seconds)` sleeps and answers True when stopped."""
        self._torch = torch
        self._stopped = threading.Event()
        self._wait = wait or self._stopped.wait

    def available(self):
        if self._torch.available():
            return (True, "")
        return (False, "The phone has no torch that logind can switch.")

    def run(self, args):
        before = self._torch.brightness()
        level = self._torch.max_brightness()
        self._stopped.clear()
        try:
            for _ in range(BLINKS):
                self._torch.set(level)
                if self._wait(HALF_SECONDS):
                    break
                self._torch.set(0)
                if self._wait(HALF_SECONDS):
                    break
        finally:
            self._torch.set(before)
        return None

    def stop(self):
        self._stopped.set()
