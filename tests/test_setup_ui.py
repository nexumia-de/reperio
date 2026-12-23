"""The setup flow in GTK: welcome -> free account -> main page ->
preferences -> sign out, with connect() replaced (no network, no Argon2id)."""
import os

import pytest

from account_fakes import Keyring

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib
    from reperio.ui import account_page, window as window_module
    from reperio.ui.ready import ReadyPage
    from reperio.ui.welcome import WelcomePage
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

import threading  # noqa: E402

from private_bus import NoBus  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.device.wakeup.unifiedpush.summary import (  # noqa: E402
    PushSummary)
from reperio.fmd import errors  # noqa: E402
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import push_config, sms_config  # noqa: E402


def wait_for(condition, seconds=5):
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + seconds * 1_000_000
    while not condition():
        assert GLib.get_monotonic_time() < deadline, "timed out"
        context.iteration(False)


class FakeService:
    def __init__(self, account, commands, state, notify=None):
        self.commands = commands
        self.account = account
        self.loop = type("Loop", (), {"lock": threading.Lock()})()
        self.started = self.stopped = False
        self.last_contact = None
        self.problem = ""
        self.messages = []
        account.logged_out = False
        account.logout = lambda: setattr(account, "logged_out", True)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def wake(self):
        pass

    def resumed(self, slept):
        pass


class FakePush:
    def __init__(self, bus, service_name, upload, wake, store, notify=None):
        self.service_name = service_name
        self.choice = "auto"
        self.started = self.forgotten = False
        self.chosen = []

    def start(self):
        self.started = True

    def sync(self):
        pass

    def choices(self):
        return [("auto", "Automatic"),
                ("org.unifiedpush.Distributor.kde", "KUnifiedPush"),
                ("off", "Off")]

    def summary(self):
        return PushSummary("Commands arrive at once", "KUnifiedPush",
                           "unifiedpush.kde.org", "Registered")

    def set_choice(self, choice):
        self.chosen.append(choice)
        self.choice = choice

    def forget(self):
        self.forgotten = True


class FakeSms:
    made = []

    def __init__(self, commands, config, changed):
        self.commands, self.configs = commands, [config]
        self.changed = changed
        self.running = None
        self.modem_present = None
        self.made.append(self)

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def update(self, config):
        self.configs.append(config)


class FakeSleep:
    made = []

    def __init__(self, resumed):
        self.resumed = resumed
        self.running = None
        self.made.append(self)

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


@pytest.fixture
def app():
    Adw.init()
    return None


def test_flow(tmp_path, monkeypatch, app):
    keys = KeyStore(Keyring())
    calls = []
    FakeSleep.made.clear()

    def fake_connect(server, username, passphrase, create, token, keys):
        calls.append((server, username, create, token))
        keys.save(b"m" * 32, b"p" * 32)

    monkeypatch.setattr(account_page.connect, "connect", fake_connect)
    store = setup_config.store(tmp_path / "account.json")
    client = Client(store, keys, registry=Registry(),
                    state_path=tmp_path / "device.json",
                    service_cls=FakeService, home=tmp_path,
                    bus=NoBus(), push_cls=FakePush,
                    push_store=push_config.store(tmp_path / "push.json"),
                    sms_store=sms_config.store(tmp_path / "sms.json"),
                    sms_cls=FakeSms, sleep_cls=FakeSleep)
    win = window_module.Window(None, store=store, keys=keys, client=client)
    nav = win._nav
    wait_for(lambda: isinstance(nav.get_visible_page(), WelcomePage))

    nav.get_visible_page().emit("hosted")
    page = nav.get_visible_page()
    assert isinstance(page, account_page.AccountPage)
    assert page._button.get_label() == "Create Account"
    page._username.set_text("alice")
    page._passphrase.set_text("pass")
    page._repeat.set_text("other")
    page._submit()
    assert "do not match" in page._message.get_label()
    assert calls == []

    page._repeat.set_text("pass")
    page._submit()
    wait_for(lambda: isinstance(nav.get_visible_page(), ReadyPage))
    assert calls == [(setup_config.HOSTED_SERVER, "alice", True, "")]
    assert store.load().username == "alice"

    assert client.service.started
    asleep, = FakeSleep.made
    assert asleep.running and asleep.resumed == client.service.resumed
    assert (tmp_path / ".config" / "autostart").is_dir()

    push = client.push
    assert push.started and push.service_name == "de.nexumia.Reperio"
    assert client.service.after_check == push.sync
    ready = nav.get_visible_page()
    assert ready.hero.title == "Connecting…"
    assert not ready.server_banner.get_revealed()
    assert not ready.autostart_banner.get_revealed()

    entry = next((tmp_path / ".config" / "autostart").iterdir())
    entry.unlink()
    client._changed()
    wait_for(ready.autostart_banner.get_revealed)
    ready.autostart_banner.emit("button-clicked")
    assert entry.is_file()
    assert not ready.autostart_banner.get_revealed()

    prefs = win.show_preferences()
    row = prefs.push_row
    assert row.get_visible() and row.get_selected() == 0
    assert row.get_subtitle() in (None, "")
    assert prefs.instant.get_description() == (
        "Commands arrive at once. While the phone sleeps, commands may not "
        "arrive until it wakes up")
    assert row.get_model().get_string(1) == "KUnifiedPush"
    row.set_selected(2)
    assert push.chosen == ["off"]

    # Commands by SMS: off at first, then on and changed; they go on
    # without the account, and so does the start at login.
    FakeSms.made.clear()
    prefs.sms.switch.set_active(True)
    sms, = FakeSms.made
    assert sms.running and sms.commands is client.service.commands
    prefs.sms.add_number("+491711234567")
    assert FakeSms.made == [sms]
    assert sms.configs[-1].numbers == ["+491711234567"]
    wait_for(ready.sms_row.get_visible)
    assert "allowed number" in ready.sms_row.get_subtitle()

    service = client.service
    win.sign_out()
    assert not asleep.running
    assert FakeSms.made == [sms] and sms.running
    assert client.needed and entry.is_file()
    after = nav.get_visible_page()
    assert isinstance(after, ReadyPage) and after is not ready
    assert not store.load().complete
    wait_for(lambda: service.account.logged_out)
    assert service.stopped and client.service is None
    assert push.forgotten and client.push is None
    assert win._preferences is None
    win.destroy()


def test_own_server_login(app):
    def fake_connect(server, username, passphrase, create, token):
        raise errors.Forbidden()

    page = account_page.AccountPage(hosted=False, connect_fn=fake_connect)
    page._create.set_active(False)
    assert page._button.get_label() == "Sign In"
    assert not page._repeat.get_visible()
    page._server.set_text("http://fmd.example.org")
    page._submit()
    assert "https://" in page._message.get_label()
    page._server.set_text("fmd.example.org")
    page._username.set_text("bob")
    page._passphrase.set_text("pass")
    page._submit()
    wait_for(lambda: page._message.get_visible())
    assert page._message.get_label() == "Wrong passphrase"
