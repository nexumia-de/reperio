"""The user's dconf settings, from inside the Flatpak where GSettings
would use the app's own keyfile. Writes go to the dconf writer on the
session bus (ca.desrt.dconf.Writer.Change with a serialised a{smv}
change set, `--talk-name=ca.desrt.dconf`); reads come from the user's
database file (reperio/platform/gvdb.py,
`--filesystem=xdg-config/dconf:ro`, mounted at the host's path).
Flatpak sets HOST_XDG_CONFIG_HOME to the host's config folder; inside a
Flatpak the own config folder is never the host's. No GTK."""
import os

from gi.repository import GLib

from reperio.platform import gvdb

NAME = "ca.desrt.dconf"
PATH = "/ca/desrt/dconf/Writer/user"
INTERFACE = "ca.desrt.dconf.Writer"


def database_path():
    config = os.environ.get("HOST_XDG_CONFIG_HOME")
    if not config:
        config = (os.path.join(GLib.get_home_dir(), ".config")
                  if os.environ.get("FLATPAK_ID")
                  else GLib.get_user_config_dir())
    return os.path.join(config, "dconf", "user")


class Dconf:
    def __init__(self, bus, path=None):
        self._bus = bus
        self._path = path or database_path()

    def can_write(self):
        return self._bus.can_reach(NAME)

    def write(self, key, value):
        """Set `key` to the GLib.Variant `value`."""
        changes = GLib.Variant("a{smv}", {key: value})
        data = changes.get_data_as_bytes().get_data()
        self._bus.call(NAME, PATH, INTERFACE, "Change",
                       GLib.Variant("(ay)", (data,)))

    def read(self, key):
        """The value of `key`, or None when the user never set it.
        OSError when the database cannot be read, ValueError when it is
        damaged. A missing folder is an error too: it means that this
        app cannot see the user's settings, not that there are none."""
        try:
            with open(self._path, "rb") as file:
                data = file.read()
        except FileNotFoundError:
            if not os.path.isdir(os.path.dirname(self._path)):
                raise
            return None
        return gvdb.read(data, key)
