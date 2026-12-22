"""`locate [last|all|cell|fused|gps] [acc=<m>]`: one fix through the
location portal, answered as a location item. GeoClue decides the
source (GNSS, Wi-Fi, cell); every provider word asks for the same fix,
except `last`, which answers the newest fix without a new search
(docs/fmd-commands.md)."""
import re
import time

from reperio.device.commands import AVAILABLE
from reperio.fmd.items import Location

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
        """`done` (threading.Event) ends this search early once it is
        set; the answer is then the best fix so far."""
        if args and all(a == "last" for a in args):
            fix, provider = self._locator.last, PROVIDER_LAST
        else:
            accuracy = _accuracy(args)
            fix = (self._locator.locate(good_enough_m=accuracy, done=done)
                   if accuracy else self._locator.locate(done=done))
            provider = PROVIDER
            if fix is None:
                fix, provider = self._locator.last, PROVIDER_LAST
        if fix is None:
            raise LookupError("no location fix")
        return [Location(lat=fix.latitude, lon=fix.longitude,
                         provider=provider, bat=self._battery(),
                         date=fix.time_ms or int(time.time() * 1000),
                         accuracy=fix.accuracy)]


def _accuracy(args):
    for arg in args:
        match = _ACC.match(arg)
        if match and int(match.group(1)) > 0:
            return int(match.group(1))
    return None
