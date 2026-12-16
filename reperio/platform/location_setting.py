"""Location services on or off: the GSettings key
org.gnome.system.location enabled, which Phosh's GeoClue agent and the
location portal honour (with it off, `locate` gets no fix). Inside the
Flatpak GSettings would write the app's own keyfile, so the change goes
straight to the user's dconf through the dconf writer on the session
bus (ca.desrt.dconf.Writer.Change with a serialised a{smv} change set).
Checked from the Flatpak on the phone (2026-12-16)."""
from gi.repository import GLib

NAME = "ca.desrt.dconf"
PATH = "/ca/desrt/dconf/Writer/user"
INTERFACE = "ca.desrt.dconf.Writer"
KEY = "/org/gnome/system/location/enabled"


class LocationSetting:
    def __init__(self, bus):
        self._bus = bus

    def available(self):
        return self._bus.can_reach(NAME)

    def set(self, on):
        changes = GLib.Variant("a{smv}", {KEY: GLib.Variant("b", bool(on))})
        data = changes.get_data_as_bytes().get_data()
        self._bus.call(NAME, PATH, INTERFACE, "Change",
                       GLib.Variant("(ay)", (data,)))
