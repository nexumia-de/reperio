""""SMS Commands" in the preferences (docs/design.md, "Preferences"):
turn commands by SMS on, the allowed numbers and the password. Saved
and applied at once through the client; removing a number offers Undo.
The dialogs are in reperio/ui/sms_dialogs.py."""
from dataclasses import replace

from gi.repository import Adw, Gtk

from phosh_toolkit.widgets import weakly

from reperio.device.sms.access import (hash_password, no_country,
                                       trunk_zero)
from reperio.ui.sms_dialogs import NumberDialog, PasswordDialog
from reperio.ui.text import escape

ABOUT = ("Reach this phone without internet, by an SMS such as “fmd "
         "locate”. Each answer is an SMS that your mobile plan may charge.")
NO_MODEM = "This phone has no modem that can send SMS"
NOBODY = "Add a number or set a password, otherwise no command is accepted"
PASSWORD_SET = "Any number can send “fmd”, the password and a command"
PASSWORD_UNSET = "Not set, only allowed numbers can send commands"
NUMBER = "Allowed number"
# For numbers added up to 0.5.0, and a 0 kept in the dialog.
NO_COUNTRY = "Does not work, the country code is missing"
CHECK_ZERO = "Probably does not work because of the {zero} after +{code}"
NOT_SAVED = "The setting could not be saved"


class SmsGroup(Adw.PreferencesGroup):
    """Its rows call it with weakly(): otherwise they would keep it, and
    through `toast` the closed preferences, in memory."""

    def __init__(self, client, toast):
        """`toast(Adw.Toast)` shows one in the preferences."""
        super().__init__(title="SMS Commands")
        self._client = client
        self._toast = toast
        self._config = client.sms_config()
        self._shown = None
        self._number_rows = []

        self.switch = Adw.SwitchRow(title="Allow Commands by SMS")
        self.switch.connect("notify::active", weakly(self._switched))
        self.add(self.switch)

        self.password_row = _button_row("Password", "go-next-symbolic")
        self.password_row.connect("activated", weakly(self._edit_password))
        self.add_row = _button_row("Add Number…", "list-add-symbolic")
        self.add_row.connect("activated", weakly(self._ask_number))
        self.add(self.password_row)
        self.add(self.add_row)
        self.refresh()

    def refresh(self):
        config = self._config
        self.switch.set_active(config.enabled)
        self.set_description(self._description())
        self.password_row.set_subtitle(
            PASSWORD_SET if config.password else PASSWORD_UNSET)
        self.password_row.set_visible(config.enabled)
        self.add_row.set_visible(config.enabled)
        self._fill_numbers(config.numbers if config.enabled else [])

    def _description(self):
        if self._config.enabled and self._client.sms_modem_present is False:
            return NO_MODEM
        if self._config.enabled and not self._config.usable:
            return NOBODY
        return ABOUT

    def _fill_numbers(self, numbers):
        if numbers == self._shown:
            return
        self._shown = list(numbers)
        # New rows go to the end of the group, so "Add Number…" is moved
        # behind them.
        for row in (*self._number_rows, self.add_row):
            self.remove(row)
        self._number_rows = [self._number_row(n) for n in numbers]
        for row in (*self._number_rows, self.add_row):
            self.add(row)

    def _number_row(self, number):
        row = Adw.ActionRow(title=escape(number), subtitle=_number_state(number))
        remove = Gtk.Button(icon_name="user-trash-symbolic",
                            valign=Gtk.Align.CENTER, tooltip_text="Remove")
        remove.add_css_class("flat")
        remove.update_property([Gtk.AccessibleProperty.LABEL],
                               [f"Remove {number}"])
        remove_number = weakly(self.remove_number)
        remove.connect("clicked", lambda *_: remove_number(number))
        row.add_suffix(remove)
        return row

    # Changes

    def _save(self, **changes):
        config = replace(self._config, **changes)
        saved = self._client.set_sms_config(config)
        if saved:
            self._config = config
        else:
            self._toast(Adw.Toast(title=NOT_SAVED))
        self.refresh()
        return saved

    def _switched(self, *_):
        # Not when refresh() set it.
        if self.switch.get_active() != self._config.enabled:
            self._save(enabled=self.switch.get_active())

    def add_number(self, number):
        """`number` as access.normalize_allowed() gives it."""
        if number not in self._config.numbers:
            self._save(numbers=[*self._config.numbers, number])

    def remove_number(self, number):
        place = self._config.numbers.index(number)
        if not self._save(numbers=[n for n in self._config.numbers
                                   if n != number]):
            return
        toast = Adw.Toast(title="Number removed", button_label="Undo")
        toast.connect("button-clicked",
                      lambda *_: self._restore(number, place))
        self._toast(toast)

    def _restore(self, number, place):
        numbers = [n for n in self._config.numbers if n != number]
        numbers.insert(place, number)
        self._save(numbers=numbers)

    def set_password(self, password):
        """"" removes it."""
        self._save(password=hash_password(password) if password else "")

    def _ask_number(self, *_):
        NumberDialog(self.add_number).present(self)

    def _edit_password(self, *_):
        PasswordDialog(bool(self._config.password),
                       self.set_password).present(self)


def _number_state(number):
    if no_country(number):
        return NO_COUNTRY
    zero = trunk_zero(number)
    return CHECK_ZERO.format(code=zero[0], zero=zero[1]) if zero else NUMBER


def _button_row(title, icon):
    row = Adw.ActionRow(title=title, activatable=True)
    row.add_suffix(Gtk.Image(
        icon_name=icon, accessible_role=Gtk.AccessibleRole.PRESENTATION))
    return row
