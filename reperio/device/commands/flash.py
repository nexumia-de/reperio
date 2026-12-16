"""`flash`: blink the torch ten times, half a second on and half a
second off, as FMD Android (commands/FlashCommand.kt at fmd-android
39b8e003); afterwards the torch is as before. Blocks for 10 s."""
import time

BLINKS = 10
HALF_SECONDS = 0.5


class Flash:
    def __init__(self, torch, sleep=time.sleep):
        self._torch = torch
        self._sleep = sleep

    def available(self):
        if self._torch.available():
            return (True, "")
        return (False, "The phone has no torch that logind can switch.")

    def run(self, args):
        before = self._torch.brightness()
        level = self._torch.max_brightness()
        try:
            for _ in range(BLINKS):
                self._torch.set(level)
                self._sleep(HALF_SECONDS)
                self._torch.set(0)
                self._sleep(HALF_SECONDS)
        finally:
            self._torch.set(before)
        return None
