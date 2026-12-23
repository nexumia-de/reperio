"""Location services on or off: the GSettings key
org.gnome.system.location enabled, which Phosh's GeoClue agent and the
location portal honour (with it off, `locate` gets no fix). Written
straight to the user's dconf (reperio/platform/dconf.py). Checked from
the Flatpak on the phone (2026-12-16)."""
from gi.repository import GLib

from reperio.platform.dconf import Dconf

KEY = "/org/gnome/system/location/enabled"


class LocationSetting:
    def __init__(self, bus, dconf=None):
        self._dconf = dconf or Dconf(bus)

    def available(self):
        return self._dconf.can_write()

    def get(self):
        """Off when the user never set it, the default of GNOME's schema;
        a distribution's own default is not visible in the Flatpak.
        OSError or ValueError when it cannot be read."""
        return bool(self._dconf.read(KEY))

    def set(self, on):
        self._dconf.write(KEY, GLib.Variant("b", bool(on)))
