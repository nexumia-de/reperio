"""Wake-up after suspend: "check now" when the phone is awake again
(docs/linux-mapping.md, "Suspend"). The poller's wait stands still while
the phone sleeps, so without this a command would wait for the rest of
it. The network is mostly not back yet at that moment, so a failed
check is tried again a few times, sooner than the poller would.

No GLib and no knowledge of FMD, like poll.py. run() blocks and belongs
in a thread of its own."""
import logging

from reperio.device.wakeup import CheckFailed

log = logging.getLogger(__name__)

# Seconds before each further try, about a minute in all; then the
# poller goes on alone.
RETRY_WAITS = (2, 3, 5, 10, 20, 20)


def catch_up(check, stop, waits=RETRY_WAITS):
    """Check at once and after each of `waits` until a check worked; the
    number of tries, 0 when none worked. Ends when `stop` (a
    threading.Event) is set, and when the server refused: trying again
    sooner than it asks could keep the account locked."""
    for tries, wait in enumerate((0, *waits), start=1):
        if stop.wait(wait):
            return 0
        try:
            check()
            return tries
        except CheckFailed as failed:
            if failed.retry_after:
                return 0
        except Exception as error:  # as in poll.py: a bug is only logged
            log.error("check ended with %s", type(error).__name__)
            return 0
    return 0
