"""Position fixes for `locate`, asked from a worker thread.
phosh_toolkit.location (the XDG location portal, GeoClue behind it)
lives on the GLib main loop, so a search is started and stopped there.

Without a window there is no parent for the portal's permission dialog:
the portal then shows it on its own, and once the user allowed the
location (the "Test" on the state page does it while the window is
open) it asks no more (docs/linux-mapping.md, "Locate without a
window")."""
import threading
import time

from gi.repository import GLib

# locate() waits at most this long for a fix; GeoClue needs a while for
# GNSS.
TIMEOUT = 90
# A fix this good ends the wait early.
GOOD_ENOUGH_M = 30


def _windowless_location():
    # Imported here: libportal's typelib is only needed for a real fix.
    from phosh_toolkit.location import Location

    class WindowlessLocation(Location):
        def _parent(self, window):
            return None if window is None else super()._parent(window)

    return WindowlessLocation(distance_m=0)


class Fix:
    """(latitude, longitude, accuracy in m, unix ms)."""

    def __init__(self, latitude, longitude, accuracy, time_ms):
        self.latitude = latitude
        self.longitude = longitude
        self.accuracy = accuracy
        self.time_ms = time_ms


class PortalLocator:
    """`start()` begins a search that reports each better fix, `locate()`
    waits for the best one. Searches can run side by side. `last` is the
    newest fix any of them reported."""

    def __init__(self, new_location=None, idle_add=GLib.idle_add):
        self._new_location = new_location or _windowless_location
        self._idle_add = idle_add
        self.last = None
        self.error = ""

    def start(self, on_fix, on_failed):
        """Search until the returned function is called. `on_fix(Fix)`
        gets the first fix and then each one more accurate than all
        before, `on_failed(message)` a refusal; both are called on the
        main loop and must not block."""
        best = []
        holder = {}

        def changed(_loc, latitude, longitude, accuracy):
            if best and accuracy >= best[0].accuracy:
                return
            fix = Fix(latitude, longitude, accuracy, int(time.time() * 1000))
            best[:] = [fix]
            self.last = fix
            on_fix(fix)

        def begin():
            location = self._new_location()
            location.connect("changed", changed)
            location.connect("failed", lambda _loc, text: on_failed(text))
            holder["location"] = location
            location.start(None)
            return False

        def end():
            location = holder.get("location")
            if location is not None:
                location.stop()
            return False

        self._idle_add(begin)
        return lambda: self._idle_add(end)

    def locate(self, timeout=TIMEOUT, good_enough_m=GOOD_ENOUGH_M,
               done=None):
        """Blocks; the best Fix found within `timeout` seconds, or None.
        `done` (threading.Event) ends this call early when the caller
        sets it; a good enough fix or a failure sets it too."""
        done = done or threading.Event()
        best = []
        failure = []

        def found(fix):
            best[:] = [fix]
            if fix.accuracy <= good_enough_m:
                done.set()

        def failed(message):
            failure.append(message)
            done.set()

        stop = self.start(found, failed)
        done.wait(timeout)
        stop()
        self.error = failure[0] if failure and not best else ""
        return best[0] if best else None
