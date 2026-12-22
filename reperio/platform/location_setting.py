"""Location services on or off: the GSettings key
org.gnome.system.location enabled, which Phosh's GeoClue agent and the
location portal honour (with it off, `locate` gets no fix). Written
straight to the user's dconf (reperio/platform/dconf.py). Checked from
the Flatpak on the phone (2026-12-16)."""
from gi.repository import GLib

from reperio.platform.dconf import Dconf

KEY = "/org/gnome/system/location/enabled"


class LocationSetting:
    def __init__(self, bus):
        self._dconf = Dconf(bus)

    def available(self):
        return self._dconf.can_write()

    def set(self, on):
        self._dconf.write(KEY, GLib.Variant("b", bool(on)))
