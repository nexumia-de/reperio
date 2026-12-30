"""SMS Commands in the preferences and "By SMS" on the main page
(ui/sms_group.py, sms_dialogs.py, ready.py) with a fake client."""
import os

import pytest

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    from reperio.ui import ready, sms_dialogs, sms_group
    from reperio.ui.sms_dialogs import NumberDialog, PasswordDialog
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from reperio.device.sms.access import password_matches  # noqa: E402
from reperio.setup.sms_config import SmsConfig  # noqa: E402
from test_main_page import client, page_for  # noqa: E402,F401

NUMBER = "+491711234567"
OTHER = "+491609876543"


class Client:
    def __init__(self, config=None):
        self.config = config or SmsConfig()
        self.sms_modem_present = None
        self.can_save = True

    def sms_config(self):
        return self.config

    def set_sms_config(self, config):
        if self.can_save:
            self.config = config
        return self.can_save


def group_for(client):  # noqa: F811
    Adw.init()
    toasts = []
    group = sms_group.SmsGroup(client, toasts.append)
    group.toasts = toasts
    return group


def shown(group):
    return [row.get_title() for row in group._number_rows]


def test_off_shows_only_the_switch():
    group = group_for(Client(SmsConfig(False, [NUMBER])))
    assert not group.switch.get_active()
    assert not group.add_row.get_visible()
    assert not group.password_row.get_visible()
    assert shown(group) == []


def test_turn_on_then_say_what_is_missing():
    client = Client()  # noqa: F811
    group = group_for(client)
    assert group.get_description() == sms_group.ABOUT
    group.switch.set_active(True)
    assert client.config.enabled and group.add_row.get_visible()
    assert group.get_description() == sms_group.NOBODY
    group.add_number(NUMBER)
    group.add_number(NUMBER)
    assert client.config.numbers == [NUMBER] == shown(group)
    assert group.get_description() == sms_group.ABOUT
    client.sms_modem_present = False
    group.refresh()
    assert group.get_description() == sms_group.NO_MODEM


def test_remove_and_undo_keeps_the_place():
    client = Client(SmsConfig(True, [NUMBER, OTHER]))  # noqa: F811
    group = group_for(client)
    group.remove_number(NUMBER)
    assert shown(group) == [OTHER]
    toast, = group.toasts
    toast.emit("button-clicked")
    assert client.config.numbers == [NUMBER, OTHER] == shown(group)


def test_password_is_kept_as_a_hash():
    client = Client(SmsConfig(True))  # noqa: F811
    group = group_for(client)
    assert group.password_row.get_subtitle() == sms_group.PASSWORD_UNSET
    group.set_password("Blue-Kite7")
    assert "Kite" not in client.config.password
    assert password_matches("Blue-Kite7", client.config.password)
    assert group.password_row.get_subtitle() == sms_group.PASSWORD_SET
    group.set_password("")
    assert client.config.password == ""


def test_a_setting_that_is_not_saved_goes_back():
    client = Client()  # noqa: F811
    client.can_save = False
    group = group_for(client)
    group.switch.set_active(True)
    assert not group.switch.get_active()
    assert [t.get_title() for t in group.toasts] == [sms_group.NOT_SAVED]


@pytest.mark.parametrize("dialog_for, wrong, right, saved", [
    (NumberDialog, "0171 1234567", "0049 171 1234567", NUMBER),
    (lambda save: PasswordDialog(True, save), "short", "Blue-Kite7",
     "Blue-Kite7")])
def test_dialogs_save_only_what_can_be_used(dialog_for, wrong, right, saved):
    Adw.init()
    got = []
    dialog = dialog_for(got.append)
    assert not dialog.get_response_enabled("save")
    assert not dialog.message.get_visible()
    dialog.row.set_text(wrong)
    assert not dialog.get_response_enabled("save")
    assert dialog.message.get_visible() and dialog.message.get_label()
    dialog.row.set_text(right)
    assert dialog.get_response_enabled("save")
    assert not dialog.message.get_visible()
    dialog.emit("response", "cancel")
    assert got == []
    dialog.emit("response", "save")
    assert got == [saved]


def test_a_number_without_country_code_says_so():
    Adw.init()
    got = []
    dialog = NumberDialog(got.append)
    dialog.row.set_text("+0171 1234567")
    assert not dialog.get_response_enabled("save")
    assert dialog.message.get_label() == sms_dialogs.NUMBER_NO_COUNTRY
    dialog.emit("response", "save")
    assert got == []


@pytest.mark.parametrize("leave_out, saved", [
    (True, NUMBER), (False, "+4901711234567")])
def test_the_zero_after_the_country_code_is_a_choice(leave_out, saved):
    Adw.init()
    got = []
    dialog = NumberDialog(got.append)
    assert not dialog.zero_row.get_visible()
    dialog.row.set_text("+49 0171 1234567")
    assert dialog.zero_row.get_visible() and dialog.zero_row.get_active()
    assert "+49" in dialog.zero_row.get_title()
    dialog.zero_row.set_active(leave_out)
    assert saved in dialog.zero_row.get_subtitle()
    assert dialog.get_response_enabled("save")
    dialog.emit("response", "save")
    assert got == [saved]


def test_the_06_of_hungary_is_left_out_whole():
    Adw.init()
    got = []
    dialog = NumberDialog(got.append)
    dialog.row.set_text("+36 06 20 123 4567")
    assert "06 After +36" in dialog.zero_row.get_title()
    assert "the 06 is" in dialog.zero_row.get_subtitle()
    dialog.emit("response", "save")
    assert got == ["+36201234567"]


@pytest.mark.parametrize("text", ["+49 171 1234567", "+39 06 12345678"])
def test_no_question_about_a_zero_that_belongs_there(text):
    Adw.init()
    got = []
    dialog = NumberDialog(got.append)
    dialog.row.set_text("+49 0171 1234567")
    dialog.row.set_text(text)
    assert not dialog.zero_row.get_visible()
    dialog.emit("response", "save")
    assert got == [text.replace(" ", "")]


def test_saved_numbers_that_cannot_match_say_so():
    """Up to 0.5.0 they were added without a word."""
    group = group_for(Client(SmsConfig(
        True, [NUMBER, "+01711234567", "+4901711234567"])))
    assert [row.get_subtitle() for row in group._number_rows] == [
        "Allowed number", sms_group.NO_COUNTRY,
        sms_group.CHECK_ZERO.format(code="49", zero="0")]


def test_password_can_be_removed_only_when_set():
    Adw.init()
    got = []
    assert not PasswordDialog(False, got.append).has_response("remove")
    PasswordDialog(True, got.append).emit("response", "remove")
    assert got == [""]


def test_main_page_says_how_to_reach_it_by_sms(client):  # noqa: F811
    page = page_for(client)
    assert not page.sms_row.get_visible()
    for config, text in ((SmsConfig(True, [NUMBER]), ready.SMS_NUMBER),
                         (SmsConfig(True, [], "x"), ready.SMS_PASSWORD)):
        client.sms = config
        client.changed()
        assert page.sms_row.get_visible()
        assert page.sms_row.get_subtitle() == text
    client.sms_modem_present = False
    client.changed()
    assert not page.sms_row.get_visible()
