"""One position fix for `locate`, asked from the worker thread the
device loop runs in. phosh_toolkit.location (the XDG location portal,
GeoClue behind it) lives on the GLib main loop, so the fix is started
and stopped there and the worker waits for it.

Without a window there is no parent for the portal's permission dialog:
the portal then shows it on its own, and once the user allowed the
location (the "Test" on the state page does it while the window is
open) it asks no more (docs/linux-mapping.md, "Locate without a
window")."""
import threading
import time

from gi.repository import GLib

# Wait at most this long for a fix; GeoClue needs a while for GNSS.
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
    """`locate(timeout)` blocks and answers the best Fix found within
    `timeout` seconds or until stop(), or None. `last` is the newest fix
    of any call."""

    def __init__(self, new_location=None, idle_add=GLib.idle_add):
        self._new_location = new_location or _windowless_location
        self._idle_add = idle_add
        self.last = None
        self.error = ""
        self._waiting = set()

    def stop(self):
        """End every running locate() now, from any thread."""
        for done in list(self._waiting):
            done.set()

    def locate(self, timeout=TIMEOUT, good_enough_m=GOOD_ENOUGH_M):
        done = threading.Event()
        best = []
        failure = []
        holder = {}

        def changed(_loc, latitude, longitude, accuracy):
            fix = Fix(latitude, longitude, accuracy, int(time.time() * 1000))
            if not best or accuracy < best[0].accuracy:
                best[:] = [fix]
            if accuracy <= good_enough_m:
                done.set()

        def failed(_loc, message):
            failure.append(message)
            done.set()

        def start():
            location = self._new_location()
            location.connect("changed", changed)
            location.connect("failed", failed)
            holder["location"] = location
            location.start(None)
            return False

        def stop():
            location = holder.get("location")
            if location is not None:
                location.stop()
            return False

        self._waiting.add(done)
        self._idle_add(start)
        try:
            done.wait(timeout)
        finally:
            self._waiting.discard(done)
        self._idle_add(stop)
        self.error = failure[0] if failure and not best else ""
        if best:
            self.last = best[0]
            return best[0]
        return None
