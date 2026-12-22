"""`locate [last|all|cell|fused|gps] [acc=<m>]`: the position through
the location portal, answered as location items: a quick one first, then
better ones (locate_search.py). GeoClue decides the source (GNSS, Wi-Fi,
cell); every provider word asks for the same search, except `last`,
which answers the newest fix without one (docs/fmd-commands.md)."""
import re
import time

from reperio.device.commands import AVAILABLE
from reperio.device.commands.locate_search import LocateSearch
from reperio.fmd.items import Location
from reperio.platform.location import GOOD_ENOUGH_M

PROVIDER = "geoclue"
PROVIDER_LAST = "geoclue (last)"
_ACC = re.compile(r"acc=(-?\d+)\Z")


class Locate:
    """`locator` is reperio.platform.location.PortalLocator, `battery`
    a function answering whole percent or -1."""

    def __init__(self, locator, battery):
        self._locator = locator
        self._battery = battery

    def available(self):
        return AVAILABLE

    def run(self, args, done=None):
        """Without `done` (from the server) the answer is a LocateSearch,
        a FollowUp. With `done` (threading.Event, the main page's Test)
        this waits for one answer, the best fix; setting `done` ends the
        wait early with the best fix so far."""
        if args and all(a == "last" for a in args):
            return [self._last_known()]
        good_enough_m = _accuracy(args) or GOOD_ENOUGH_M
        if done is None:
            return [LocateSearch(self._locator, self._answer, good_enough_m)]
        fix = self._locator.locate(good_enough_m=good_enough_m, done=done)
        return [self._last_known() if fix is None else self._answer(fix)]

    def _last_known(self):
        if self._locator.last is None:
            raise LookupError("no location fix")
        return self._answer(self._locator.last, last_known=True)

    def _answer(self, fix, last_known=False):
        return Location(lat=fix.latitude, lon=fix.longitude,
                        provider=PROVIDER_LAST if last_known else PROVIDER,
                        bat=self._battery(),
                        date=fix.time_ms or int(time.time() * 1000),
                        accuracy=fix.accuracy)


def _accuracy(args):
    for arg in args:
        match = _ACC.match(arg)
        if match and int(match.group(1)) > 0:
            return int(match.group(1))
    return None
