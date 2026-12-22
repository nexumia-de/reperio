"""Whether feedbackd lets this app ring in silent mode, and allowing it.
feedbackd honours the `important` hint of `ring` only for app ids in
`org.sigxcpu.feedbackd allow-important` (docs/linux-mapping.md, `ring`).
Allowing adds the app id and keeps every entry already there; when the
user never changed the key, the list starts from feedbackd's default.
No GTK."""
from gi.repository import GLib

from reperio.platform.dconf import Dconf

KEY = "/org/sigxcpu/feedbackd/allow-important"
# The schema default of feedbackd 0.8.11 (data/org.sigxcpu.feedbackd
# .gschema.xml at v0.8.11), the version on the phone; the schema itself
# is not inside the Flatpak.
DEFAULT = ("mobi.phosh.Shell", "mobi.phosh.Stevia",
           "org.sigxcpu.FbdAlertSlider", "org.gnome.clocks", "sm.puri.OSK0")


class ImportantApps:
    def __init__(self, bus, app_id, dconf=None):
        self._dconf = dconf or Dconf(bus)
        self._app_id = app_id

    def allowed(self):
        """True or False; None when the setting cannot be read."""
        try:
            return self._app_id in self._current()
        except (OSError, ValueError, GLib.Error):
            return None

    def can_allow(self):
        return self._dconf.can_write() and self.allowed() is not None

    def allow(self):
        apps = self._current()
        if self._app_id not in apps:
            self._dconf.write(KEY, GLib.Variant("as", apps + [self._app_id]))

    def _current(self):
        value = self._dconf.read(KEY)
        return list(DEFAULT if value is None else value)
