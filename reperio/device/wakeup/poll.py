"""Wake-up by polling: "check now" every `interval` seconds, later after
a failed check (docs/linux-mapping.md, "Wake-up", option C). The safety
net under any push method.

No GLib and no knowledge of FMD: `check` is a function that raises
wakeup.CheckFailed when it could not reach the server. run() blocks and
belongs in a thread of its own; the wait is a threading.Event, so tests
pass their own.
"""
import logging

from reperio.device.wakeup import CheckFailed

log = logging.getLogger(__name__)

# "Every few minutes" (docs/linux-mapping.md); FMD Server sets no limit
# on GET /data/command.
INTERVAL = 300
# The longest wait after repeated failures, as a multiple of the
# interval: a phone that was offline is back within this time.
MAX_FACTOR = 6


class Poller:
    def __init__(self, check, interval=INTERVAL, max_interval=None):
        if interval <= 0:
            raise ValueError("the interval must be positive")
        self._check = check
        self.interval = interval
        self.max_interval = max(
            interval, max_interval or interval * MAX_FACTOR)
        self.failures = 0

    def step(self):
        """One check; the seconds to wait before the next one. After a
        failure the wait doubles per failure in a row (2, 4, ... times
        the interval) up to max_interval, and is never shorter than the
        failure's retry_after."""
        try:
            self._check()
        except CheckFailed as failed:
            self.failures += 1
            delay = min(self.interval * 2 ** min(self.failures, 30),
                        self.max_interval)
            return max(delay, failed.retry_after)
        except Exception as error:  # a bug must not end the polling
            log.error("check ended with %s", type(error).__name__)
            self.failures += 1
            return self.max_interval
        self.failures = 0
        return self.interval

    def run(self, stop):
        """Check at once, then again and again until `stop` (a
        threading.Event) is set."""
        while not stop.is_set():
            if stop.wait(self.step()):
                break
