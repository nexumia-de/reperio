"""Closed pages and dialogs are freed (issue #112), closed windows too
(#113): each is opened in a shown window over a real Client with fakes,
closed as the user does, and then nothing may hold it. Answers that come
after that find no widgets and must not fail. What this does not show:
the memory of a phone. Needs a display."""
import gc
import os
import threading
import time
from collections import Counter

import pytest

from account_fakes import Keyring

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
    from phosh_toolkit import closing
    from reperio.ui import delete_account, silent_mode
    from reperio.ui import window as window_module
    from reperio.ui.ready import ReadyPage
    from reperio.ui.sms_dialogs import NumberDialog, PasswordDialog
    from reperio.ui.welcome import WelcomePage
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from private_bus import NoBus  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.fmd import errors  # noqa: E402
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import appearance, push_config, sms_config  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup.sms_config import SmsConfig  # noqa: E402
from test_setup_ui import (FakePush, FakeService, FakeSleep,  # noqa: E402
                           FakeSms, wait_for)

TIMES = 3
NUMBER = "+491711234567"
CONFIG = setup_config.AccountConfig(server="https://fmd.example.org",
                                    username="demo-phone")


class Command:
    """Locate, Ring and Flash of a phone that can do all three."""

    def available(self):
        return True, ""

    def run(self, _args, _end=None):
        return []

    def stop(self):
        pass


class Rig:
    def __init__(self, tmp_path):
        self.keys = KeyStore(Keyring())
        registry = Registry()
        for name in ("locate", "ring", "flash"):
            registry.register(name, Command())
        self.client = Client(
            setup_config.store(tmp_path / "account.json"), self.keys,
            registry=registry, state_path=tmp_path / "device.json",
            service_cls=FakeService, home=tmp_path, bus=NoBus(),
            push_cls=FakePush,
            push_store=push_config.store(tmp_path / "push.json"),
            sms_store=sms_config.store(tmp_path / "sms.json"),
            sms_cls=FakeSms, sleep_cls=FakeSleep)
        self._appearance = appearance.store(tmp_path / "appearance.json")
        self.open_window()
        assert isinstance(self.page, WelcomePage)

    def open_window(self):
        """Another window over the same client, as the app opens it after
        the last one was closed."""
        self.window = window_module.Window(
            None, client=self.client, appearance=self._appearance)
        self.window.present()
        self.nav = self.window._nav
        wait_for(lambda: isinstance(self.page, (WelcomePage, ReadyPage)))
        wait_for(self.page.get_mapped)

    def close_window(self):
        """As the user does; returns weak references to the window and the
        app's widgets in it."""
        window, self.window, self.nav = self.window, None, None
        refs = parts(window)
        window.close()
        assert not window.get_realized()
        return refs

    @property
    def page(self):
        return self.nav.get_visible_page()

    def back(self):
        """Back, until the page has slid out: before that the navigation
        view takes no other page with its tag."""
        page = self.page
        assert self.nav.pop()
        wait_for(lambda: page.get_parent() is None)

    def sign_in(self):
        self.keys.save(b"m" * 32, b"p" * 32)
        self.window._account_done(None, CONFIG)
        assert isinstance(self.page, ReadyPage)

    def sms_only(self):
        assert self.client.set_sms_config(SmsConfig(True, [NUMBER]))
        wait_for(lambda: isinstance(self.page, ReadyPage))

    def preferences(self):
        """The preferences, once they are open."""
        return opened(self.window.show_preferences())


@pytest.fixture
def rig(tmp_path):
    Adw.init()
    rig = Rig(tmp_path)
    yield rig
    if rig.window is not None:
        rig.window.destroy()


def wait(seconds):
    end = time.monotonic() + seconds
    wait_for(lambda: time.monotonic() > end, seconds + 5)


def opened(dialog):
    # libadwaita 1.5 forgets a close() that comes while it opens.
    wait_for(dialog.get_mapped)
    wait(0.4)
    return dialog


def close(dialog):
    dialog.close()
    wait_for(lambda: dialog.get_parent() is None)


def parts(widget):
    """Weak references to `widget` and the app's own widgets in it (not
    all: libadwaita 1.5 keeps the inner widgets of every closed
    Adw.PreferencesDialog, a bare one too). To GTK's objects, as PyGObject
    3.56 drops the Python object of a widget that is still shown, so a dead
    weakref.ref() would prove nothing."""
    return [widget.weak_ref(),
            *(part.weak_ref() for part in closing._inside(widget)
              if type(part).__module__.startswith("reperio."))]


def left(refs):
    """The types of what is still there after a while."""
    end = time.monotonic() + 5
    while any(ref() for ref in refs) and time.monotonic() < end:
        wait(0.05)
        gc.collect()
    return Counter(type(ref()).__name__ for ref in refs
                   if ref() is not None)


# Pages

def account_form(rig, signal):
    rig.page.emit(signal)
    return rig.page


def test_a_closed_account_form_is_freed(rig):
    refs = []
    for signal in ("hosted", "own-server") * TIMES:
        refs += parts(account_form(rig, signal))
        rig.back()
    assert len(refs) >= 2 * TIMES
    assert not left(refs)


def test_a_closed_add_account_page_is_freed(rig):
    rig.sms_only()
    refs = []
    for _ in range(TIMES):
        rig.page.emit("add-account")
        assert isinstance(rig.page, WelcomePage)
        refs += parts(rig.page)
        rig.back()
    assert not left(refs)


def test_replaced_first_pages_are_freed(rig):
    """Sign In and Sign Out replace every page, pushed ones included."""
    refs = []
    for _ in range(TIMES):
        refs += parts(rig.page)             # welcome
        refs += parts(account_form(rig, "hosted"))
        # libadwaita 1.5 keeps a page replaced while it slides in; no
        # sign-in is that fast.
        wait(0.4)
        rig.sign_in()
        refs += parts(rig.page)             # main page with the commands
        rig.window.sign_out()
        assert isinstance(rig.page, WelcomePage)
    assert "RunTestButton" in {type(ref()).__name__ for ref in refs}
    assert not left(refs)


def test_a_new_first_page_takes_the_focus(rig):
    """The keyboard goes on in the page that replaces the form, but not in
    a text field, which would open the on-screen keyboard."""
    form = account_form(rig, "hosted")
    wait(0.4)
    assert form.child_focus(Gtk.DirectionType.TAB_FORWARD)
    assert rig.window.get_focus().is_ancestor(form)
    rig.sign_in()
    wait_for(lambda: rig.window.get_focus() is not None)
    focus = rig.window.get_focus()
    assert focus.is_ancestor(rig.page)
    assert not isinstance(focus, Gtk.Editable)


# Dialogs

@pytest.mark.parametrize("account", [False, True],
                         ids=["no-account", "account"])
def test_closed_preferences_are_freed(rig, account):
    assert rig.client.set_sms_config(SmsConfig(True, [NUMBER]))
    if account:
        rig.sign_in()
    refs = []
    for _ in range(TIMES):
        dialog = rig.preferences()
        refs += parts(dialog)
        close(dialog)
        del dialog
    assert {"PreferencesDialog", "SmsGroup"} <= {
        type(ref()).__name__ for ref in refs}
    assert not left(refs)


def test_the_rows_of_the_sms_group_act(rig):
    """They call it weakly: while it is shown it must not count as gone."""
    dialog = rig.preferences()
    rows = [dialog.sms.switch, dialog.sms.add_row, dialog.sms.password_row]
    del dialog
    gc.collect()
    switch, *questions = rows
    switch.set_active(True)
    assert rig.client.sms_config().enabled
    for row, kind in zip(questions, (NumberDialog, PasswordDialog)):
        row.emit("activated")
        question = opened(rig.window.get_visible_dialog())
        assert isinstance(question, kind)
        close(question)


def test_a_new_first_page_leaves_the_focus_in_the_preferences(rig):
    dialog = rig.preferences()
    # A dialog moves the focus to its first row itself, some frames after it
    # is mapped; later than the test it would take it from the switch.
    wait_for(lambda: isinstance(rig.window.get_focus(), Gtk.ListBoxRow))
    dialog.sms.switch.grab_focus()
    focus = rig.window.get_focus()
    assert focus.is_ancestor(dialog)
    rig.sms_only()
    assert rig.window.get_focus() is focus


def number(rig, preferences):
    preferences.sms._ask_number()


def password(rig, preferences):
    preferences.sms._edit_password()


def sign_out(rig, preferences):
    preferences.sign_out_button.emit("clicked")


def delete(rig, preferences):
    preferences.delete_button.emit("clicked")


def not_deleted(rig, preferences):
    delete_account.failed(preferences, errors.Forbidden())


@pytest.mark.parametrize("ask", [number, password, sign_out, delete,
                                 not_deleted], ids=lambda f: f.__name__)
def test_a_closed_question_of_the_preferences_is_freed(rig, ask):
    rig.sign_in()
    preferences = rig.preferences()
    refs = []
    for _ in range(TIMES):
        ask(rig, preferences)
        question = opened(rig.window.get_visible_dialog())
        assert isinstance(question, Adw.AlertDialog)
        refs += parts(question)
        close(question)
        del question
    assert not left(refs)
    refs = parts(preferences)
    close(preferences)
    del preferences
    assert not left(refs)


# Late answers

def test_a_form_left_during_the_sign_in_is_freed(rig, monkeypatch, capfd):
    """The error finds the form without its fields and says nothing."""
    answer = threading.Event()

    def refuse(*_args):
        answer.wait(5)
        raise errors.Forbidden()
    monkeypatch.setattr(rig.client, "sign_in", refuse)
    page = account_form(rig, "hosted")
    page._username.set_text("alice")
    page._passphrase.set_text("pass")
    page._repeat.set_text("pass")
    page._submit()
    refs = parts(page)
    rig.nav.pop()
    wait_for(lambda: closing.closed(page))
    del page
    answer.set()
    assert not left(refs)
    assert "Traceback" not in capfd.readouterr().err


def test_a_sign_in_that_worked_after_back_still_counts(rig, monkeypatch,
                                                       capfd):
    answer = threading.Event()

    def accept(*_args):
        answer.wait(5)
        rig.keys.save(b"m" * 32, b"p" * 32)
    monkeypatch.setattr(rig.client, "sign_in", accept)
    page = account_form(rig, "hosted")
    page._username.set_text("alice")
    page._passphrase.set_text("pass")
    page._repeat.set_text("pass")
    page._submit()
    rig.nav.pop()
    wait_for(lambda: closing.closed(page))
    answer.set()
    wait_for(lambda: isinstance(rig.page, ReadyPage))
    assert rig.client.config.username == "alice"
    assert "Traceback" not in capfd.readouterr().err


def test_answers_for_a_main_page_that_is_gone(rig, monkeypatch, capfd):
    """Try Again, Unlock and the client's changes after Sign Out."""
    rig.sign_in()
    page = rig.page
    answers = []
    monkeypatch.setattr(rig.client, "check_now", answers.append)
    monkeypatch.setattr(rig.client, "start_saved", answers.append)
    page.server_banner.emit("button-clicked")
    page.keyring_banner.emit("button-clicked")
    checked, unlocked = answers
    refs = parts(page)
    rig.window.sign_out()
    wait_for(lambda: closing.closed(page))
    checked()
    unlocked(None)
    page._refresh()
    del page, checked, unlocked
    answers.clear()
    assert not left(refs)
    assert "Traceback" not in capfd.readouterr().err


def test_the_silent_mode_answer_opens_no_dialog_without_its_page(
        rig, monkeypatch):
    rig.sign_in()
    button = next(part for part in closing._inside(rig.page)
                  if isinstance(part, silent_mode.SilentModeButton))
    presented = []
    monkeypatch.setattr(Adw.AlertDialog, "present",
                        lambda dialog, _parent: presented.append(dialog))
    button._present((False, True), None)
    assert len(presented) == 1
    rig.window.sign_out()
    wait_for(lambda: button.get_root() is None)
    button._present((False, True), None)
    assert len(presented) == 1


@pytest.mark.parametrize("error", [None, errors.Forbidden()],
                         ids=["deleted", "refused"])
def test_delete_account_ends_after_its_preferences(rig, monkeypatch, error):
    """The preferences do not close while it runs, except by force."""
    rig.sign_in()
    answers = []
    monkeypatch.setattr(rig.client, "delete_account", answers.append)
    preferences = rig.preferences()
    rig.window.delete_account()
    preferences.force_close()
    wait_for(lambda: closing.closed(preferences))
    if error is None:
        rig.client.log_out()
    answers[0](error)
    if error is None:
        assert isinstance(rig.page, WelcomePage)
    else:
        alert = opened(rig.window.get_visible_dialog())
        assert alert.get_heading() == "Account Not Deleted"


# Windows

def on_welcome(rig):
    pass


def on_account_form(rig):
    account_form(rig, "hosted")
    wait(0.4)       # it slides in


def on_main_page(rig):
    if rig.client.config is None:
        rig.sign_in()


def after_preferences(rig):
    close(rig.preferences())


@pytest.mark.parametrize("use", [on_welcome, on_account_form, on_main_page,
                                 after_preferences],
                         ids=lambda f: f.__name__)
def test_closed_windows_are_freed(rig, use):
    """The client runs on and outlives them."""
    refs = []
    for _ in range(TIMES):
        use(rig)
        refs += rig.close_window()
        rig.open_window()
    assert not left(refs)
    refs = rig.close_window()
    assert not left(refs)
    assert not rig.client._listeners


def test_a_window_destroyed_under_its_preferences_is_freed(rig):
    dialog = rig.preferences()
    dialog.sms.switch.grab_focus()
    refs = [*parts(dialog), *parts(rig.window)]
    del dialog
    rig.window.destroy()
    rig.window = rig.nav = None
    assert not left(refs)


def test_answers_for_a_window_that_is_gone(rig, monkeypatch, capfd):
    """The saved account was read, the client changed, a toast came."""
    answers = []
    monkeypatch.setattr(rig.client, "start_saved", answers.append)
    window = window_module.Window(None, client=rig.client,
                                  appearance=rig._appearance)
    window.present()
    wait_for(window.get_mapped)
    window.close()
    wait_for(lambda: closing.closed(window))
    answers[0](None)
    window._client_changed()
    window.add_toast(Adw.Toast(title="Late"))
    refs = [window.weak_ref()]
    del window
    answers.clear()
    assert not left(refs)
    assert "Traceback" not in capfd.readouterr().err


@pytest.mark.parametrize("preferences", [False, True],
                         ids=["form", "preferences-open"])
def test_a_sign_in_that_worked_after_its_window_still_counts(
        rig, monkeypatch, capfd, preferences):
    answer = threading.Event()

    def accept(*_args):
        answer.wait(5)
        rig.keys.save(b"m" * 32, b"p" * 32)
    monkeypatch.setattr(rig.client, "sign_in", accept)
    page = account_form(rig, "hosted")
    page._username.set_text("alice")
    page._passphrase.set_text("pass")
    page._repeat.set_text("pass")
    page._submit()
    del page
    window = rig.window
    if preferences:
        rig.preferences()
        refs = parts(window)
        window.destroy()        # close() would close only the dialog
        rig.window = rig.nav = None
    else:
        refs = rig.close_window()
    wait_for(lambda: closing.closed(window))
    del window
    answer.set()
    wait_for(lambda: rig.client.config is not None)
    assert rig.client.config.username == "alice"
    assert not left(refs)
    rig.open_window()
    assert isinstance(rig.page, ReadyPage)
    assert "Traceback" not in capfd.readouterr().err


@pytest.mark.parametrize("error", [None, errors.Forbidden()],
                         ids=["deleted", "refused"])
def test_delete_account_ends_after_its_window(rig, monkeypatch, capfd,
                                              error):
    rig.sign_in()
    answers = []
    monkeypatch.setattr(rig.client, "delete_account", answers.append)
    rig.preferences()
    window = rig.window
    window.delete_account()
    window.destroy()
    refs = parts(window)
    rig.window = rig.nav = None
    wait_for(lambda: closing.closed(window))
    del window
    answers[0](error)
    answers.clear()
    assert not left(refs)
    assert "Traceback" not in capfd.readouterr().err
