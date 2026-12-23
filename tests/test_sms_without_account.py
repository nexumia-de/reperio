"""Commands by SMS without an account on an FMD Server (issue #79): the
client runs them before and without the keyring, keeps the process and
the autostart entry for them, and the window shows the main page for
them. The modem, the service and the keyring are fakes; no SMS is sent."""
import os

import pytest

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    from reperio.ui import ready as ready_module
    from reperio.ui import window as window_module
    from reperio.ui.welcome import WelcomePage
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from private_bus import NoBus  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import autostart  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import push_config, sms_config  # noqa: E402
from reperio.setup.sms_config import SmsConfig  # noqa: E402
from test_locked_keyring import CONFIG, LockedKeyring  # noqa: E402
from test_main_page import Command, Service as Commands  # noqa: E402
from test_setup_ui import (  # noqa: E402
    FakePush, FakeService, FakeSleep, FakeSms, wait_for)

NUMBER = "+491711234567"
ON = SmsConfig(True, [NUMBER])


class Rig:
    """A client on files in `folder`; `made` are its SmsCommands."""

    def __init__(self, folder, sms=None, account=False, locked=False):
        FakeSms.made.clear()
        self.folder = folder
        self.keyring = LockedKeyring()
        keys = KeyStore(self.keyring)
        self.store = setup_config.store(folder / "account.json")
        if account:
            self.store.save(CONFIG)
            keys.save(b"m" * 32, b"p" * 32)
        self.keyring.locked = locked
        sms_store = sms_config.store(folder / "sms.json")
        if sms is not None:
            sms_store.save(sms)
        self.client = Client(
            self.store, keys,
            registry=Commands({"ring": Command()}).commands,
            state_path=folder / "device.json", service_cls=FakeService,
            home=folder, bus=NoBus(), push_cls=FakePush,
            push_store=push_config.store(folder / "push.json"),
            sms_store=sms_store, sms_cls=FakeSms, sleep_cls=FakeSleep)

    @property
    def made(self):
        return FakeSms.made

    @property
    def starts_at_login(self):
        return autostart.enabled(self.folder)

    def read(self):
        results = []
        self.client.start_saved(results.append)
        wait_for(lambda: results)

    def modem(self, present):
        self.made[-1].modem_present = present
        self.made[-1].changed()


# The client

def test_runs_without_an_account(tmp_path):
    rig = Rig(tmp_path, ON)
    rig.read()
    sms, = rig.made
    assert sms.running and sms.commands is rig.client.commands
    assert rig.client.service is None and rig.client.config is None
    assert rig.client.needed and rig.starts_at_login
    assert rig.client.sms_reachable is None
    rig.modem(True)
    assert rig.client.sms_reachable is True


def test_does_not_wait_for_the_keyring(tmp_path):
    rig = Rig(tmp_path, ON, account=True, locked=True)
    rig.keyring.answer.clear()          # the prompt is open
    rig.client.start_saved()
    assert rig.made[0].running and rig.client.needed
    rig.keyring.answer.set()
    wait_for(lambda: rig.client.locked)
    assert rig.made[0].running and rig.client.service is None


def test_nobody_allowed_keeps_nothing_alive(tmp_path):
    rig = Rig(tmp_path, SmsConfig(True))
    rig.read()
    assert not rig.client.needed and not rig.starts_at_login
    assert rig.client.sms_reachable is False


def test_the_setting_starts_and_ends_it(tmp_path):
    rig = Rig(tmp_path)
    rig.read()
    assert rig.made == [] and not rig.client.needed
    assert rig.client.set_sms_config(ON)
    assert rig.client.needed and rig.starts_at_login
    assert rig.client.set_sms_config(SmsConfig(False, [NUMBER]))
    assert not rig.made[0].running
    assert not rig.client.needed and not rig.starts_at_login


@pytest.mark.parametrize("locked", [False, True])
def test_turning_it_off_leaves_an_account_alone(tmp_path, locked):
    rig = Rig(tmp_path, ON, account=True, locked=locked)
    rig.read()
    assert rig.client.set_sms_config(SmsConfig())
    assert rig.client.needed and rig.starts_at_login


@pytest.mark.parametrize("sms", [ON, SmsConfig()])
def test_sign_out_ends_only_what_needs_the_account(tmp_path, sms):
    rig = Rig(tmp_path, sms, account=True)
    rig.read()
    assert rig.client.service is not None
    done = []
    rig.client.log_out(lambda: done.append(True))
    wait_for(lambda: done)
    assert rig.client.service is None
    assert [s.running for s in rig.made] == [True] * sms.usable
    assert rig.client.needed == rig.starts_at_login == sms.usable


# The window

class Shown:
    def __init__(self, rig):
        Adw.init()
        self.rig = rig
        self.window = window_module.Window(None, store=rig.store,
                                           client=rig.client)
        wait_for(lambda: self.window._home is not None)

    @property
    def page(self):
        return self.window._nav.get_visible_page()

    @property
    def tag(self):
        return self.page.get_tag()


def test_from_welcome_to_the_main_page_and_back(tmp_path):
    rig = Rig(tmp_path)
    shown = Shown(rig)
    assert isinstance(shown.page, WelcomePage)
    shown.page.emit("sms")
    group = shown.window._preferences.sms
    group.switch.set_active(True)
    group.add_number(NUMBER)
    wait_for(lambda: shown.tag == "ready")
    page = shown.page
    assert page.hero.title == "Connecting…"
    assert page.sms_row.get_subtitle() == ready_module.SMS_NUMBER
    assert [r.get_title() for r in page.commands._rows] == ["Ring"]
    rig.modem(True)
    wait_for(lambda: page.hero.title == "This Phone Can Be Found")
    assert page.hero.line == ready_module.SMS_LINE
    assert shown.page is page
    rig.modem(False)
    wait_for(lambda: page.hero.line == ready_module.NO_MODEM_LINE)
    assert page.hero.title == "This Phone Cannot Be Found Right Now"
    group.remove_number(NUMBER)
    wait_for(lambda: shown.tag == "welcome")
    shown.window.destroy()


def test_autostart_banner_without_an_account(tmp_path):
    rig = Rig(tmp_path, ON)
    shown = Shown(rig)
    assert not shown.page.autostart_banner.get_revealed()
    autostart.disable(tmp_path)
    rig.modem(True)
    wait_for(shown.page.autostart_banner.get_revealed)
    shown.window.destroy()


def test_add_an_account_from_the_main_page(tmp_path):
    rig = Rig(tmp_path, ON)
    shown = Shown(rig)
    shown.page.add_account_row.emit("activated")
    assert shown.tag == "add-account"
    shown.page.emit("hosted")
    assert shown.tag == "account"
    # A change of the setting takes no form away, going back shows it.
    form = shown.page
    rig.client.set_sms_config(SmsConfig())
    settled = []
    from gi.repository import GLib
    GLib.idle_add(lambda: settled.append(True) and False)
    wait_for(lambda: settled)
    assert shown.page is form
    shown.window._nav.pop_to_tag("ready")
    wait_for(lambda: shown.tag == "welcome")
    # And the form's result shows the main page of the account.
    rig.client.set_sms_config(ON)
    wait_for(lambda: shown.tag == "ready")
    shown.window._account_done(None, CONFIG)
    assert rig.client.service is not None
    assert not hasattr(shown.page, "add_account_row")
    assert len([s for s in rig.made if s.running]) == 1
    shown.window.destroy()


def test_found_by_sms_while_the_server_or_the_keyring_is_not(tmp_path):
    rig = Rig(tmp_path, ON, account=True, locked=True)
    shown = Shown(rig)
    page = shown.page
    assert page.hero.title == "This Phone Cannot Be Found Right Now"
    rig.modem(True)
    wait_for(lambda: page.hero.title == "This Phone Can Be Found")
    assert page.hero.line == ready_module.SMS_LOCKED_LINE
    assert page.keyring_banner.get_revealed()

    rig.keyring.locked = False
    rig.read()
    rig.client.service.problem = "The server could not be reached."
    rig.modem(True)
    wait_for(page.server_banner.get_revealed)
    assert page.hero.title == "This Phone Can Be Found"
    assert page.hero.line == ready_module.SMS_FAILING_LINE
    shown.window.destroy()


@pytest.mark.parametrize("sms, modem, text", [
    (ON, True, "found only by SMS"), (ON, False, "no longer be found"),
    (SmsConfig(), None, "no longer be found")])
def test_the_questions_say_whether_sms_still_finds_it(
        tmp_path, monkeypatch, sms, modem, text):
    alerts = []
    monkeypatch.setattr(Adw.AlertDialog, "present",
                        lambda alert, _parent: alerts.append(alert))
    rig = Rig(tmp_path, sms, account=True)
    shown = Shown(rig)
    if modem is not None:
        rig.modem(modem)
    preferences = shown.window.show_preferences()
    preferences.sign_out_button.emit("clicked")
    preferences.delete_button.emit("clicked")
    assert [text in alert.get_body() for alert in alerts] == [True, True]
    alerts[0].emit("response", "sign-out")
    assert shown.tag == ("ready" if sms.usable else "welcome")
    shown.window.destroy()
