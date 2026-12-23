"""Delete Account in the preferences, from the button to the fake FMD
Server and back: real Client, Account and Api, a service that never
polls."""
import os
import threading

import pytest

from account_fakes import NAME, PASSPHRASE, Keyring, make

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    from reperio.ui import window as window_module
    from reperio.ui.preferences import DELETE_SUBTITLE
    from reperio.ui.ready import ReadyPage
    from reperio.ui.welcome import WelcomePage
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from private_bus import NoBus  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import push_config, sms_config  # noqa: E402
from test_setup_ui import FakePush, FakeSleep, wait_for  # noqa: E402


class QuietService:
    def __init__(self, account, commands, state, notify=None):
        self.account = account
        self.commands = commands
        self.loop = type("Loop", (), {"lock": threading.Lock()})()
        self.stopped = False
        self.last_contact = None
        self.problem = ""
        self.messages = []

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def wake(self):
        pass

    def resumed(self, slept):
        pass


class Rig:
    def __init__(self, fake_fmd, tmp_path, monkeypatch):
        self.alerts = []
        monkeypatch.setattr(Adw.AlertDialog, "present",
                            lambda alert, _parent: self.alerts.append(alert))
        self.keyring = Keyring()
        make(fake_fmd, self.keyring).register(PASSPHRASE)
        fake_fmd.expire_sessions()  # as after a restart of the app
        self.store = setup_config.store(tmp_path / "account.json")
        self.store.save(setup_config.AccountConfig(server=fake_fmd.url,
                                                   username=NAME))
        keys = KeyStore(self.keyring)
        self.client = Client(
            self.store, keys, registry=Registry(),
            state_path=tmp_path / "device.json", service_cls=QuietService,
            home=tmp_path, bus=NoBus(), push_cls=FakePush,
            push_store=push_config.store(tmp_path / "push.json"),
            sms_store=sms_config.store(tmp_path / "sms.json"),
            sleep_cls=FakeSleep)
        self.window = window_module.Window(
            None, store=self.store, keys=keys, client=self.client)
        wait_for(lambda: isinstance(self.page, ReadyPage))
        self.service, self.push = self.client.service, self.client.push
        self.preferences = self.window.show_preferences()

    @property
    def page(self):
        return self.window._nav.get_visible_page()

    def answer(self, response):
        self.preferences.delete_button.emit("clicked")
        alert = self.alerts[-1]
        assert alert.get_heading() == "Delete Account?"
        assert NAME in alert.get_body()
        alert.emit("response", response)


@pytest.fixture
def rig(fake_fmd, kdf, tmp_path, monkeypatch):
    Adw.init()
    rig = Rig(fake_fmd, tmp_path, monkeypatch)
    yield rig
    rig.window.destroy()


def test_cancel_changes_nothing(rig, fake_fmd):
    fake_fmd.seen.clear()
    rig.answer("cancel")
    assert fake_fmd.seen == [] and rig.client.service is rig.service
    assert rig.preferences.delete_button.get_sensitive()


def test_deletes_on_the_server_and_here(rig, fake_fmd):
    rig.answer("delete")
    assert rig.preferences.delete_row.get_subtitle() == "Deleting…"
    assert not rig.preferences.delete_button.get_sensitive()
    assert not rig.preferences.sign_out_button.get_sensitive()
    assert not rig.preferences.get_can_close()
    wait_for(lambda: isinstance(rig.page, WelcomePage))
    assert NAME not in fake_fmd.accounts
    assert rig.keyring.values == {} and not rig.store.load().complete
    assert rig.client.service is None and rig.client.config is None
    assert rig.window._preferences is None
    wait_for(lambda: rig.push.forgotten)
    assert rig.service.stopped
    assert len(rig.alerts) == 1  # the question, no error


def test_works_when_the_preferences_closed_behind_the_question(
        rig, fake_fmd):
    rig.preferences.delete_button.emit("clicked")
    rig.preferences.force_close()
    rig.window._preferences = None  # as its "closed" does
    rig.alerts[-1].emit("response", "delete")
    assert not rig.window._preferences.delete_button.get_sensitive()
    wait_for(lambda: isinstance(rig.page, WelcomePage))
    assert NAME not in fake_fmd.accounts


def test_after_a_refusal_the_phone_can_still_be_found(rig, fake_fmd):
    fake_fmd.failed[NAME] = 7
    rig.answer("delete")
    wait_for(lambda: len(rig.alerts) == 2)
    assert rig.alerts[-1].get_heading() == "Account Not Deleted"
    assert "locked" in rig.alerts[-1].get_body()
    assert NAME in fake_fmd.accounts
    assert rig.keyring.values and rig.store.load().complete
    assert rig.client.service is rig.service and not rig.service.stopped
    assert not rig.push.forgotten
    assert isinstance(rig.page, ReadyPage)
    assert rig.preferences.delete_row.get_subtitle() == DELETE_SUBTITLE
    assert rig.preferences.delete_button.get_sensitive()
    assert rig.preferences.sign_out_button.get_sensitive()
    assert rig.preferences.get_can_close()

    # The same dialog works once the server agrees.
    fake_fmd.failed.clear()
    rig.answer("delete")
    wait_for(lambda: isinstance(rig.page, WelcomePage))
    assert NAME not in fake_fmd.accounts


def test_an_account_the_server_does_not_know_is_not_called_deleted(
        rig, fake_fmd):
    del fake_fmd.accounts[NAME]
    rig.answer("delete")
    wait_for(lambda: len(rig.alerts) == 2)
    assert "sign out" in rig.alerts[-1].get_body()
    assert rig.keyring.values and rig.client.service is rig.service


def test_an_account_file_that_cannot_be_written_does_not_get_stuck(
        rig, fake_fmd, monkeypatch):
    def full(_config):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(rig.store, "save", full)
    rig.answer("delete")
    wait_for(lambda: isinstance(rig.page, WelcomePage))
    wait_for(lambda: rig.service.stopped)
    assert NAME not in fake_fmd.accounts and rig.keyring.values == {}
