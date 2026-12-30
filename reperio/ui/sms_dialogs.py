"""The two small dialogs of "SMS Commands" (reperio/ui/sms_group.py):
add an allowed number, set or remove the password. The button that saves
works only while the entry can be used; a line below says what is
wrong."""
from gi.repository import Adw, Gtk

from reperio.device.sms.access import (no_country, normalize,
                                       normalize_allowed, password_problem,
                                       trunk_zero)

NUMBER_BODY = ("Commands from this number are accepted without a password. "
               "Enter it with its country code, such as +49\u00a0171\u00a02345678.")
NUMBER_WRONG = "Enter the whole number, beginning with + or 00"
NUMBER_NO_COUNTRY = "The country code is missing, none begins with 0"
ZERO_TITLE = "Leave Out the {zero} After +{code}"
ZERO_LEFT_OUT = ("Adds {number}, as the {zero} is usually only dialed "
                 "within the country")
ZERO_KEPT = "Adds {number}, which probably does not work"
PASSWORD_BODY = ("Send “fmd”, the password and a command from any phone. "
                 "That phone then needs no password for 10 minutes. The "
                 "password stays readable in the messages of both phones.")


class _EntryDialog(Adw.AlertDialog):
    """`row` is the entry, `more` are rows below it; `_check(text)`
    answers (value, problem)."""

    def __init__(self, heading, body, row, save_label, *more):
        super().__init__(heading=heading, body=body)
        self.row = row
        self.message = Gtk.Label(wrap=True, xalign=0, margin_top=6)
        self.message.add_css_class("caption")
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        rows.add_css_class("boxed-list")
        for each in (row, *more):
            rows.append(each)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(rows)
        box.append(self.message)
        self.set_extra_child(box)
        self.add_response("cancel", "Cancel")
        self.add_response("save", save_label)
        self.set_response_appearance("save",
                                     Adw.ResponseAppearance.SUGGESTED)
        self.set_default_response("save")
        self.set_close_response("cancel")
        self.row.connect("changed", lambda *_: self._changed())
        self.connect("response", self._response)
        self._changed()

    def _changed(self):
        text = self.row.get_text()
        value, problem = self._check(text)
        self.set_response_enabled("save", bool(value))
        self.message.set_label(problem if text else "")
        self.message.set_visible(bool(text and problem))

    def _response(self, _dialog, response):
        if response == "save":
            value, _problem = self._check(self.row.get_text())
            if value:
                self._save(value)


class NumberDialog(_EntryDialog):
    """`zero_row` shows for a number with a 0 after its country code. It
    is a question, since the 0 is right in a few countries."""

    def __init__(self, save):
        self._save = save
        self.zero_row = Adw.SwitchRow(active=True, visible=False)
        super().__init__(
            "Add Number", NUMBER_BODY,
            Adw.EntryRow(title="Phone Number",
                         input_purpose=Gtk.InputPurpose.PHONE), "Add",
            self.zero_row)
        self.zero_row.connect("notify::active", lambda *_: self._changed())

    def _changed(self):
        super()._changed()
        number = normalize_allowed(self.row.get_text())
        zero = trunk_zero(number) if number else None
        self.zero_row.set_visible(zero is not None)
        if zero is None:
            return
        code, digits, without = zero
        self.zero_row.set_title(ZERO_TITLE.format(zero=digits, code=code))
        self.zero_row.set_subtitle(
            ZERO_LEFT_OUT.format(number=without, zero=digits)
            if self.zero_row.get_active()
            else ZERO_KEPT.format(number=number))

    def _check(self, text):
        number = normalize_allowed(text)
        if number is None:
            missing = no_country(normalize(text) or "")
            return None, NUMBER_NO_COUNTRY if missing else NUMBER_WRONG
        zero = trunk_zero(number)
        if zero and self.zero_row.get_active():
            number = zero[-1]
        return number, ""


class PasswordDialog(_EntryDialog):
    """`save(password)`, with "" to remove the one that is set."""

    def __init__(self, is_set, save):
        self._save = save
        super().__init__("Change Password" if is_set else "Set Password",
                         PASSWORD_BODY,
                         Adw.PasswordEntryRow(title="Password"), "Save")
        if is_set:
            self.add_response("remove", "Remove")
            self.set_response_appearance(
                "remove", Adw.ResponseAppearance.DESTRUCTIVE)
            self.connect("response", self._remove)

    def _remove(self, _dialog, response):
        if response == "remove":
            self._save("")

    @staticmethod
    def _check(text):
        problem = password_problem(text)
        return "" if problem else text, problem
