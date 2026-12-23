"""The search behind `locate` from the server: the first fix is posted
at once, however coarse, and a better one as soon as it comes, because a
cold GNSS start indoors takes minutes and the controller shows the
newest location. Runs in a thread of its own (device/follow_ups.py)."""
import queue
import time

from reperio.device.commands import FollowUp

# How long the phone looks for a better fix.
SEARCH_SECONDS = 5 * 60
# Without any fix by then, the last known one is posted meanwhile.
LAST_KNOWN_AFTER = 90
# A fix is posted during the search when its accuracy radius is at most
# this share of the posted one's; a smaller gain waits for the end. That
# keeps the uploads few.
WORTH_POSTING = 0.5

_STOP = object()
_FAILED = object()


class LocateSearch(FollowUp):
    """`locator` is reperio.platform.location.PortalLocator, `answer`
    makes the Location of (fix, last_known). A fix of `good_enough_m`
    ends the search once it is posted."""

    def __init__(self, locator, answer, good_enough_m,
                 seconds=SEARCH_SECONDS, last_known_after=LAST_KNOWN_AFTER):
        self._locator = locator
        self._answer = answer
        self._good_enough_m = good_enough_m
        self._seconds = seconds
        self._last_known_after = last_known_after
        # What happened: a Fix, _FAILED or _STOP.
        self._events = queue.SimpleQueue()

    def stop(self):
        self._events.put(_STOP)

    def run(self, post, few=False):
        """`few`: at most the first fix, a good enough one or the best
        one at the end, and the end's only when it is worth it."""
        stop_locator = self._locator.start(
            self._events.put, lambda _message: self._events.put(_FAILED))
        try:
            self._search(post, few)
        finally:
            stop_locator()

    def _search(self, post, few):
        """A post that failed counts as not posted: the next better fix
        or the end of the search tries again."""
        begin = time.monotonic()
        best = posted = None
        known = False  # whether the last known fix had its turn
        while True:
            waiting_for_first = best is None and not known
            event = self._next(begin + (
                min(self._last_known_after, self._seconds)
                if waiting_for_first else self._seconds))
            if event is _STOP:
                return
            if event is _FAILED or event is None:
                if waiting_for_first:
                    known = True
                    if self._locator.last is not None:
                        post(self._answer(self._locator.last,
                                          last_known=True))
                    if event is None:
                        continue
                break
            best = event
            if (self._worth_posting(best, posted, few)
                    and post(self._answer(best))):
                posted = best
                if best.accuracy <= self._good_enough_m:
                    return
        if best is None:
            raise LookupError("no location fix")  # for the log
        if best is not posted and (
                not few or self._worth_posting(best, posted)):
            post(self._answer(best))

    def _next(self, deadline):
        """The next event, or None at `deadline`."""
        try:
            return self._events.get(
                timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            return None

    def _worth_posting(self, fix, posted, few=False):
        return (posted is None or fix.accuracy <= self._good_enough_m
                or not few and fix.accuracy <= posted.accuracy * WORTH_POSTING)
