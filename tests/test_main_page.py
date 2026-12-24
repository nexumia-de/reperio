"""The main page and the preferences in GTK with a fake client: the
headline for each state, the banners, the commands in task order with
plain words when one is unavailable, the server's messages, and the
Instant Commands group without a push service."""
import os
import time

import pytest

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
    from reperio.ui import hero
    from reperio.ui.commands_group import UNAVAILABLE
    from reperio.ui.preferences import PreferencesDialog
    from reperio.ui.ready import AUTOSTART_FAILED, FAILING_LINE, ReadyPage
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from reperio.device.commands import Registry  # noqa: E402
from reperio.device.wakeup.unifiedpush.summary import (  # noqa: E402
    POLLING, with_sleep)
from reperio.setup import appearance  # noqa: E402
from reperio.setup.config import AccountConfig  # noqa: E402
from reperio.setup.sms_config import SmsConfig  # noqa: E402

CONFIG = AccountConfig(server="https://server.fmd-foss.org",
                       username="demo-phone")


class Command:
    def __init__(self, reason=""):
        self.reason = reason

    def available(self):
        return (not self.reason, self.reason)


class Service:
    def __init__(self, commands):
        registry = Registry()
        for name, command in commands.items():
            registry.register(name, command)
        self.commands = registry
        self.last_contact = None
        self.problem = ""
        self.messages = []


class Client:
    def __init__(self, service, autostart=True):
        self.service = service
        self.push = None
        self.config = CONFIG
        self.locked = self.session_only = False
        self.sms = SmsConfig()
        self.sms_modem_present = None
        self.commands = service.commands if service is not None else None
        self.autostart = autostart
        self.can_enable = True
        self.checks = 0
        self._listeners = []

    def sms_config(self):
        return self.sms

    @property
    def sms_reachable(self):
        return self.sms_modem_present if self.sms.usable else False

    def connect(self, listener):
        self._listeners.append(listener)
        return listener

    def disconnect(self, listener):
        self._listeners.remove(listener)

    def changed(self):
        for listener in list(self._listeners):
            listener()

    def autostart_enabled(self):
        return self.autostart

    def enable_autostart(self):
        self.autostart = self.can_enable
        return self.can_enable

    def check_now(self, done=None):
        self.checks += 1
        if done:
            done()


@pytest.fixture
def client():
    Adw.init()
    return Client(Service({"lock": Command(), "ring": Command(),
                           "locate": Command()}))


def page_for(client):
    return ReadyPage(CONFIG, Gtk.MenuButton(), client)


def rows(group):
    return group._rows


def test_headline_follows_the_state(client):
    page = page_for(client)
    assert (page.hero.state, page.hero.title) == (hero.STARTING,
                                                  "Connecting…")
    assert page.hero.line == ""
    client.service.last_contact = time.time()
    client.changed()
    assert page.hero.title == "This Phone Can Be Found"
    assert page.hero.line == "Last contact just now"
    assert not page.server_banner.get_revealed()

    client.service.problem = "The server could not be reached."
    client.changed()
    assert page.hero.state == hero.FAILING
    assert page.hero.title == "This Phone Cannot Be Found Right Now"
    assert page.hero.line == FAILING_LINE
    assert page.server_banner.get_revealed()
    page.server_banner.emit("button-clicked")
    assert client.checks == 1


def test_banner_when_autostart_is_missing(client):
    client.autostart = False
    assert page_for(client).autostart_banner.get_revealed()


def test_autostart_banner_turns_it_on(client):
    client.autostart = False
    page = page_for(client)
    page.autostart_banner.emit("button-clicked")
    assert client.autostart
    assert not page.autostart_banner.get_revealed()


def test_autostart_banner_says_when_turning_on_fails(client):
    client.autostart = False
    client.can_enable = False
    page = page_for(client)
    toasts = []
    page.connect("toast", lambda _page, text: toasts.append(text))
    page.autostart_banner.emit("button-clicked")
    assert toasts == [AUTOSTART_FAILED]
    assert page.autostart_banner.get_revealed()


def test_commands_in_task_order_with_plain_words(client):
    client.commands = Service({
        "lock": Command("The shell offers no way to lock the screen."),
        "ring": Command(), "locate": Command()}).commands
    page = page_for(client)
    shown = [(r.get_title(), r.get_subtitle()) for r in rows(page.commands)]
    assert shown == [("Locate", "Shows where this phone is"),
                     ("Ring", "Rings at full volume"),
                     ("Lock", UNAVAILABLE)]
    assert not any("shell" in subtitle for _, subtitle in shown)


def test_messages_only_when_there_are_any(client):
    page = page_for(client)
    assert not page._messages.get_visible()
    client.service.messages = [(int(time.time() * 1000), 0, "Hello <you>")]
    client.changed()
    assert page._messages.get_visible()
    row = page._message_rows[0]
    assert (row.get_title(), row.get_subtitle()) == ("Hello &lt;you&gt;",
                                                     "Just now")


def test_preferences_without_push(client, tmp_path):
    dialog = PreferencesDialog(appearance.store(tmp_path / "a.json"),
                               client)
    assert dialog.instant.get_description() == with_sleep(POLLING)
    assert not dialog.push_row.get_visible()
    assert dialog._autostart.get_subtitle() == "Yes"
    signed_out = []
    dialog.connect("sign-out", lambda *_: signed_out.append(True))
    dialog.emit("sign-out")
    assert signed_out == [True]


def test_preferences_without_account_show_sms_but_no_account(client,
                                                             tmp_path):
    client.config = client.service = None
    dialog = PreferencesDialog(appearance.store(tmp_path / "a.json"), client)
    client.changed()
    assert dialog.sms.get_visible()
    assert not hasattr(dialog, "instant")
    assert not hasattr(dialog, "delete_row")


def test_style_choice_is_applied_and_kept(tmp_path):
    Adw.init()
    store = appearance.store(tmp_path / "a.json")
    dialog = PreferencesDialog(store, None)
    labels = dialog.style_row.get_model()
    assert [labels.get_string(i) for i in range(labels.get_n_items())] == [
        "Follow System", "Light", "Dark"]
    assert dialog.style_row.get_selected() == 0
    manager = Adw.StyleManager.get_default()
    try:
        dialog.style_row.set_selected(2)
        assert manager.get_color_scheme() == Adw.ColorScheme.FORCE_DARK
        assert appearance.store(tmp_path / "a.json").load().style == "dark"
        reopened = PreferencesDialog(appearance.store(tmp_path / "a.json"),
                                     None)
        assert reopened.style_row.get_selected() == 2
    finally:
        manager.set_color_scheme(Adw.ColorScheme.DEFAULT)


def test_ring_row_has_the_silent_mode_info_left_of_test(client):
    page = page_for(client)
    ring = [r for r in rows(page.commands) if r.get_title() == "Ring"][0]
    buttons = []

    def walk(widget):
        while widget is not None:
            if isinstance(widget, Gtk.Button):
                buttons.append(widget)
            walk(widget.get_first_child())
            widget = widget.get_next_sibling()
    walk(ring.get_first_child())
    assert [b.get_tooltip_text() or b.get_label() for b in buttons] == [
        "Ringing in silent mode", "Test"]
