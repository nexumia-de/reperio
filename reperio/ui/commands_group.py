""""Remote Commands" on the main page: Locate, Ring, Lock and the
switches in task order, each with an icon and what it does; Locate,
Ring and Flash have a Test button. A command this phone cannot run shows a warning icon and a
plain sentence; the technical reason goes to the log only
(docs/design.md, "Main page")."""
import logging

from gi.repository import Adw, Gtk

from phosh_toolkit import tasks

import reperio

log = logging.getLogger(__name__)

TEST_RING_SECONDS = 5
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
}
TESTABLE = ("locate", "ring", "flash")
# feedbackd lets an event beat the silent profile only for app ids in
# the setting `org.sigxcpu.feedbackd allow-important`
# (docs/linux-mapping.md, `ring`); the Flatpak cannot edit it. The dialog
# names the running id and never offers a command that overwrites the list.
SILENT_HELP = (
    "In silent mode the phone only vibrates, unless Reperio is allowed "
    "to ring anyway. Add this app ID to the list of important apps in "
    "the feedbackd setting, keeping the entries already there. Phosh "
    "Mobile Settings may offer this too.")


class CommandsGroup(Adw.PreferencesGroup):
    def __init__(self, toast):
        """`toast(text)` shows the result of a test."""
        super().__init__(title="Remote Commands")
        self._toast = toast
        self._rows = []
        self._shown = None
        self._reasons = {}

    def fill(self, service):
        status = service.commands.status() if service is not None else {}
        names = sorted(status, key=_order)
        shown = [(n, status[n][0]) for n in names]
        self._log_reasons(status)
        if shown == self._shown:
            return
        self._shown = shown
        for row in self._rows:
            self.remove(row)
        self._rows = [self._row(service, name, available)
                      for name, available in shown]
        for row in self._rows:
            self.add(row)
        self.set_visible(bool(self._rows))

    def _row(self, service, name, available):
        title, icon, what = COMMANDS.get(name, (name.title(), "", ""))
        row = Adw.ActionRow(title=title,
                            subtitle=what if available else UNAVAILABLE)
        image = Gtk.Image(icon_name="dialog-warning-symbolic"
                          if not available else icon or None)
        if not available:
            image.add_css_class("warning")
        row.add_prefix(image)
        if available and name in TESTABLE:
            test = Gtk.Button(label="Test", valign=Gtk.Align.CENTER)
            test.update_property([Gtk.AccessibleProperty.LABEL],
                                 [f"Test {title}"])
            test.connect("clicked", self._test, service, name)
            row.add_suffix(test)
        if available and name == "ring":
            row.add_suffix(self._silent_help_button())
        return row

    def _silent_help_button(self):
        button = Gtk.Button(icon_name="dialog-information-symbolic",
                            valign=Gtk.Align.CENTER, tooltip_text=
                            "Ringing in silent mode")
        button.add_css_class("flat")
        button.update_property([Gtk.AccessibleProperty.LABEL],
                               ["Ringing in silent mode"])
        button.connect("clicked", self._show_silent_help)
        return button

    def _show_silent_help(self, button):
        command = Gtk.Label(label=reperio.app_id(), selectable=True,
                            wrap=True, xalign=0)
        command.add_css_class("monospace")
        dialog = Adw.AlertDialog(heading="Ringing in Silent Mode",
                                 body=SILENT_HELP)
        dialog.set_extra_child(command)
        dialog.add_response("close", "Close")
        dialog.present(button)

    def _log_reasons(self, status):
        reasons = {n: reason for n, (ok, reason) in status.items() if not ok}
        for name, reason in reasons.items():
            if self._reasons.get(name) != reason:
                log.info("%s is not available: %s", name, reason)
        self._reasons = reasons

    def _test(self, button, service, name):
        command = service.commands.get(name)
        if command is None:
            return
        button.set_sensitive(False)
        args = (str(TEST_RING_SECONDS),) if name == "ring" else ()

        def done(answers, error):
            button.set_sensitive(True)
            if error is not None:
                self._toast("The test failed")
            elif name == "locate":
                accuracy = answers[0].accuracy if answers else None
                self._toast("Location found" + (
                    f", accurate to {accuracy:.0f} m" if accuracy else ""))
            elif name == "flash":
                self._toast("The torch blinked")
            else:
                self._toast(f"Ringing for {TEST_RING_SECONDS} seconds. "
                            "Silent? See the info button")
        tasks.run(lambda: list(command.run(args) or ()), done)


def _order(name):
    keys = list(COMMANDS)
    return (keys.index(name) if name in keys else len(keys), name)
