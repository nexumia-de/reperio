""""Remote Commands" on the main page: Locate, Ring, Lock and the
switches in task order, each with an icon and what it does; Locate,
Ring and Flash have a Test button (reperio/ui/test_button.py), Ring an
info button about silent mode left of it (reperio/ui/silent_mode.py).
A command this phone cannot run shows a warning icon and a
plain sentence; the technical reason goes to the log only
(docs/design.md, "Main page")."""
import logging

from gi.repository import Adw, Gtk

from reperio.ui.silent_mode import SilentModeButton
from reperio.ui.test_button import RunTestButton

log = logging.getLogger(__name__)

UNAVAILABLE = "Not available on this system"
# Name -> title, icon, what it does; in the order people use them.
COMMANDS = {
    "locate": ("Locate", "find-location-symbolic",
               "Shows where this phone is"),
    "ring": ("Ring", "audio-volume-high-symbolic", "Rings at full volume"),
    "lock": ("Lock", "system-lock-screen-symbolic", "Locks the screen"),
    "flash": ("Flash", "display-brightness-symbolic",
              "Blinks the torch for 10 seconds"),
    "ringermode": ("Sound Mode", "audio-volume-muted-symbolic",
                   "Switches between sound, vibration and silent"),
    "gps": ("Location Services", "location-services-active-symbolic",
            "Turns location services on or off"),
    "bluetooth": ("Bluetooth", "bluetooth-active-symbolic",
                  "Turns Bluetooth on or off"),
    "stats": ("Network Status", "network-wireless-symbolic",
              "Answers an SMS with addresses and Wi-Fi networks nearby"),
    "bluetoothscan": ("Bluetooth Scan", "system-search-symbolic",
                      "Answers an SMS with Bluetooth devices nearby"),
}
TESTABLE = ("locate", "ring", "flash")


class CommandsGroup(Adw.PreferencesGroup):
    def __init__(self, toast):
        """`toast(text)` shows the result of a test."""
        super().__init__(title="Remote Commands")
        self._toast = toast
        self._rows = []
        self._shown = None
        self._reasons = {}

    def fill(self, commands):
        """`commands` is the client's registry; None: nothing runs."""
        status = commands.status() if commands is not None else {}
        names = sorted(status, key=_order)
        shown = [(n, status[n][0]) for n in names]
        self._log_reasons(status)
        if shown == self._shown:
            return
        self._shown = shown
        for row in self._rows:
            self.remove(row)
        self._rows = [self._row(commands, name, available)
                      for name, available in shown]
        for row in self._rows:
            self.add(row)
        self.set_visible(bool(self._rows))

    def _row(self, commands, name, available):
        title, icon, what = COMMANDS.get(name, (name.title(), "", ""))
        row = Adw.ActionRow(title=title,
                            subtitle=what if available else UNAVAILABLE)
        image = Gtk.Image(icon_name="dialog-warning-symbolic"
                          if not available else icon or None)
        if not available:
            image.add_css_class("warning")
        row.add_prefix(image)
        note = None
        if available and name == "ring":
            silent = SilentModeButton(self._toast)
            row.add_suffix(silent)
            note = silent.note
        command = commands.get(name) if available else None
        if command is not None and name in TESTABLE:
            row.add_suffix(RunTestButton(command, name, title, self._toast,
                                         note))
        return row

    def _log_reasons(self, status):
        reasons = {n: reason for n, (ok, reason) in status.items() if not ok}
        for name, reason in reasons.items():
            if self._reasons.get(name) != reason:
                log.info("%s is not available: %s", name, reason)
        self._reasons = reasons


def _order(name):
    keys = list(COMMANDS)
    return (keys.index(name) if name in keys else len(keys), name)
