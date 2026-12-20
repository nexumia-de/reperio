"""The info button left of Ring's Test: whether Reperio may ring while
the phone is in silent mode, and **Allow Ringing**, which adds the app
to feedbackd's important apps (reperio/platform/important_apps.py).
When the setting cannot be read or written, the dialog explains the
setting and shows the app id to add, never a command that overwrites
the list (docs/design.md, "Main page")."""
from gi.repository import Adw, Gtk

from phosh_toolkit import tasks

import reperio
from reperio.platform import dbus
from reperio.platform.important_apps import ImportantApps

TITLE = "Ringing in Silent Mode"
TOOLTIP = "Ringing in silent mode"
ALLOWED = "Reperio rings at full volume even when the phone is silent"
ASK = ("In silent mode the phone only vibrates. Allow Reperio to ring "
       "anyway, so you can hear the phone when you look for it")
MANUAL = ("In silent mode the phone only vibrates. To let Reperio ring "
          "anyway, add this app ID to the list “allow-important” of the "
          "setting org.sigxcpu.feedbackd, for example in dconf Editor, "
          "and keep the entries already there")


class SilentModeButton(Gtk.Button):
    def __init__(self, toast, apps=None):
        super().__init__(icon_name="dialog-information-symbolic",
                         valign=Gtk.Align.CENTER, tooltip_text=TOOLTIP)
        self.add_css_class("flat")
        self.update_property([Gtk.AccessibleProperty.LABEL], [TOOLTIP])
        self._toast = toast
        self._apps = apps or ImportantApps(dbus.session(), reperio.app_id())
        self.allowed = None
        self.connect("clicked", self._clicked)
        self.refresh()

    def refresh(self):
        tasks.run(self._apps.allowed, self._read)

    def note(self):
        """The hint for the ring test toast."""
        return "" if self.allowed else "Silent? Tap the info button"

    def _read(self, allowed, _error):
        self.allowed = allowed

    def _clicked(self, _button):
        tasks.run(lambda: (self._apps.allowed(), self._apps.can_allow()),
                  self._present)

    def _present(self, state, error):
        allowed, can_allow = state if error is None else (None, False)
        self.allowed = allowed
        body = ALLOWED if allowed else ASK if can_allow else MANUAL
        dialog = Adw.AlertDialog(heading=TITLE, body=body)
        dialog.add_response("close", "Close")
        dialog.set_close_response("close")
        if not allowed and can_allow:
            dialog.add_response("allow", "Allow Ringing")
            dialog.set_response_appearance(
                "allow", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("allow")
            dialog.connect("response", self._response)
        elif not allowed:
            app_id = Gtk.Label(label=reperio.app_id(), selectable=True,
                               wrap=True, xalign=0)
            app_id.add_css_class("monospace")
            dialog.set_extra_child(app_id)
        dialog.present(self)

    def _response(self, _dialog, response):
        if response == "allow":
            tasks.run(self._apps.allow, self._allowed)

    def _allowed(self, _result, error):
        if error is not None:
            self._toast("Ringing in silent mode could not be allowed")
            return
        self.allowed = True
        self._toast("Reperio can now ring in silent mode")
