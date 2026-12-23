"""A keyring that cannot be unlocked at first and works later (issue #69):
the client says so instead of taking it for "no account", reads the keys
again only when asked, and starts once they can be read. The keyring is a
fake; the real prompt and the Secret portal are not part of these tests."""
import os
import threading

import pytest

pytest.importorskip("gi")

from account_fakes import Keyring  # noqa: E402
from phosh_toolkit.keyring import KeyringUnavailable  # noqa: E402
from private_bus import NoBus, wait_for  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.device.wakeup.unifiedpush import distributor  # noqa: E402
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.platform.keyring_notice import (  # noqa: E402
    BY_SMS, ID, KeyringNotice, NOT_AT_ALL)
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import push_config, sms_config  # noqa: E402

CONFIG = setup_config.AccountConfig("https://fmd.example.org", "alice")


class LockedKeyring(Keyring):
    """Refuses until unlocked; `prompts` counts the calls that would have
    opened the password prompt, `answer` lets one wait for its answer.
    With `portal`, as in a Flatpak, clear() prompts too. What store()
    could not put there is in `memory`; without it (forget_memory()) this
    is the keyring as the next process finds it."""

    def __init__(self):
        super().__init__()
        self.locked = True
        self.refuse_store = False
        self.portal = False
        self.memory = {}
        self.prompts = 0
        self.answer = threading.Event()
        self.answer.set()

    def _prompt(self):
        if self.locked:
            self.prompts += 1
            assert self.answer.wait(10)

    def store(self, kind, value):
        if self.refuse_store:
            self.memory[kind] = value
        else:
            self.memory.pop(kind, None)
            super().store(kind, value)

    def lookup(self, kind):
        return self.memory.get(kind) or super().lookup(kind)

    def read(self, kind):
        if kind in self.memory:
            return self.memory[kind]
        self._prompt()
        if self.locked:
            raise KeyringUnavailable("prompt dismissed")
        return super().read(kind)

    def clear(self, kind):
        self.memory.pop(kind, None)
        if self.portal:
            self._prompt()
        return not self.locked and super().clear(kind)

    def forget_memory(self):
        self.memory.clear()

    def session_only(self, kind):
        return kind in self.memory


class Service:
    def __init__(self, account, commands, state, notify=None):
        self.account = account
        self.commands = commands
        self.loop = type("Loop", (), {"lock": threading.Lock()})()
        self.last_contact = None
        self.problem = ""
        self.messages = []
        account.logout = account._keys.clear

    def start(self):
        pass

    def stop(self):
        pass

    def resumed(self, slept):
        pass


class Sleep:
    """In place of SleepWatch, which listens on the system bus."""

    def __init__(self, resumed):
        pass

    def start(self):
        pass

    def stop(self):
        pass


@pytest.fixture
def keyring():
    keyring = LockedKeyring()
    KeyStore(keyring).save(b"m" * 32, b"p" * 32)
    return keyring


@pytest.fixture
def client(tmp_path, keyring):
    store = setup_config.store(tmp_path / "account.json")
    store.save(CONFIG)
    return Client(store, KeyStore(keyring), registry=Registry(),
                  state_path=tmp_path / "device.json", service_cls=Service,
                  home=tmp_path, sms_store=sms_config.store(
                      tmp_path / "sms.json"), sleep_cls=Sleep)


def read(client):
    results = []
    client.start_saved(results.append)
    wait_for(lambda: results)
    return results[0]


def test_locked_first_then_started(client, keyring):
    assert read(client) == CONFIG
    assert client.locked and client.needed and client.service is None
    # One prompt for both keys, and none by itself afterwards.
    assert keyring.prompts == 1

    keyring.locked = False
    assert read(client) == CONFIG
    assert client.service is not None and not client.locked
    assert not client.session_only


def test_no_keys_is_no_account(client, keyring):
    keyring.locked = False
    keyring.values.clear()
    assert read(client) is None
    assert not client.locked and not client.needed


def test_unlocked_keyring_without_keys_ends_the_locked_state(client, keyring):
    read(client)
    keyring.locked = False
    keyring.values.clear()
    assert read(client) is None
    assert not client.locked and client.config is None


def test_a_running_client_does_not_ask_the_keyring(client, keyring):
    keyring.locked = False
    read(client)
    keyring.locked = True
    assert read(client) == CONFIG
    assert keyring.prompts == 0


def test_reads_at_the_same_time_share_one_prompt(client, keyring):
    keyring.answer.clear()
    results = []
    client.start_saved(results.append)     # the application's start
    client.start_saved(results.append)     # its window
    keyring.answer.set()
    wait_for(lambda: len(results) == 2)
    assert keyring.prompts == 1


def test_sign_out_during_the_prompt_starts_nothing(client, keyring):
    read(client)
    keyring.answer.clear()
    client.start_saved(lambda _config: pytest.fail("signed out"))
    wait_for(lambda: keyring.prompts == 2)
    done = []
    client.log_out(lambda: done.append(True))
    wait_for(lambda: done)
    keyring.locked = False
    keyring.answer.set()
    from phosh_toolkit import tasks
    later = []
    tasks.run(lambda: None, lambda *_: later.append(True))
    wait_for(lambda: later)
    assert client.service is None and not client.needed
    # The keys stay, see test_keys_left.py.
    assert client.keys_left


@pytest.fixture
def push(tmp_path, monkeypatch):
    """The registration an earlier run left in push.json; `calls` are the
    Unregister calls the distributor got."""
    store = push_config.store(tmp_path / "push.json")
    store.save(push_config.PushConfig(
        distributor="org.unifiedpush.Distributor.kde", token="token",
        endpoint="https://push.example.org/up"))
    calls = []
    monkeypatch.setattr(distributor, "unregister",
                        lambda _bus, name, token: calls.append((name, token)))
    return type("PushRig", (), {"store": store, "calls": calls})()


def test_sign_out_while_locked_ends_the_push_registration(
        client, keyring, push):
    client._bus, client._push_store = NoBus(), push.store
    read(client)
    assert client.locked and client.push is None
    order = []
    client.keys.clear = lambda: order.append(list(push.calls))
    done = []
    client.log_out(lambda: done.append(True))
    wait_for(lambda: done)
    unregister = ("org.unifiedpush.Distributor.kde", "token")
    assert push.calls == [unregister]
    # Before the keys, whose removal can wait for a password prompt.
    assert order == [[unregister]]
    assert push.store.load() == push_config.PushConfig()


def test_sign_out_during_the_prompt_ends_the_push_registration(
        client, keyring, push):
    client._bus, client._push_store = NoBus(), push.store
    keyring.answer.clear()
    client.start_saved()
    wait_for(lambda: keyring.prompts == 1)
    done = []
    client.log_out(lambda: done.append(True))
    wait_for(lambda: push.calls)
    keyring.answer.set()
    wait_for(lambda: done)
    assert push.store.load() == push_config.PushConfig()


def test_sign_out_while_locked_keeps_the_push_choice(client, push):
    config = push.store.load()
    config.choice = config.distributor
    push.store.save(config)
    client._bus, client._push_store = NoBus(), push.store
    read(client)
    done = []
    client.log_out(lambda: done.append(True))
    wait_for(lambda: done)
    assert push.store.load() == push_config.PushConfig(config.choice)


def test_refused_store_is_session_only(client, keyring):
    keyring.refuse_store = True
    client.keys.save(b"m" * 32, b"p" * 32)
    assert not client.session_only      # nothing runs yet
    client.start(CONFIG)
    assert client.session_only


# The notification

class App:
    def __init__(self):
        self.calls = []

    def send_notification(self, name, _notification):
        self.calls.append(("send", name))

    def withdraw_notification(self, name):
        self.calls.append(("withdraw", name))


def test_notice_only_without_a_window_and_once():
    app = App()
    notice = KeyringNotice(app)
    notice.update(False, False)
    notice.update(True, True)
    assert app.calls == []
    notice.update(True, False)
    notice.update(True, False)
    assert app.calls == [("send", ID)]
    notice.update(False, True)
    notice.update(False, True)
    assert app.calls == [("send", ID), ("withdraw", ID)]


@pytest.fixture
def notices(monkeypatch):
    """The (title, body) of every notification made."""
    from reperio.platform import keyring_notice
    made = []

    class Notification:
        @staticmethod
        def new(title):
            made.append((title,))
            return Notification()

        def set_body(self, body):
            made[-1] += (body,)

        def set_priority(self, _priority):
            pass
    monkeypatch.setattr(keyring_notice.Gio, "Notification", Notification)
    return made


@pytest.mark.parametrize("by_sms, text", [(False, NOT_AT_ALL),
                                          (True, BY_SMS)])
def test_notice_says_whether_sms_still_works(notices, by_sms, text):
    KeyringNotice(App()).update(True, False, by_sms=by_sms)
    assert notices == [text]


def test_notice_waits_until_the_modem_is_known(notices):
    notice = KeyringNotice(App())
    notice.update(True, False, by_sms=None)
    assert notices == []
    notice.update(True, False, by_sms=False)
    assert notices == [NOT_AT_ALL]


@pytest.mark.parametrize("first, then", [(True, False), (False, True)])
def test_notice_is_corrected_when_the_modem_is_known_later(
        notices, first, then):
    app = App()
    notice = KeyringNotice(app)
    notice.update(True, False, by_sms=first)
    notice.update(True, True, by_sms=then)   # the window says it itself
    assert len(notices) == 1
    notice.update(True, False, by_sms=then)
    notice.update(True, False, by_sms=then)
    texts = {True: BY_SMS, False: NOT_AT_ALL}
    assert notices == [texts[first], texts[then]]
    notice.update(False, False)
    assert app.calls == [("send", ID), ("send", ID), ("withdraw", ID)]


# The window

@pytest.fixture
def window(client):
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw
        from reperio.ui.window import Window
    except (ImportError, ValueError) as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"GTK stack not available: {error}")
    Adw.init()
    win = Window(None, client=client)
    yield win
    win.destroy()


def shown(window, tag):
    page = window._nav.get_visible_page()
    return page if page.get_tag() == tag else None


def test_window_asks_again_with_unlock(window, client, keyring):
    wait_for(lambda: shown(window, "ready"))
    page = shown(window, "ready")
    assert page.keyring_banner.get_revealed()
    assert page.hero.title == "This Phone Cannot Be Found Right Now"
    toasts = []
    page.connect("toast", lambda _page, text: toasts.append(text))
    page.keyring_banner.emit("button-clicked")
    assert not page.keyring_banner.get_sensitive()
    wait_for(lambda: toasts)
    assert page.keyring_banner.get_sensitive()
    assert keyring.prompts == 2

    keyring.locked = False
    page.keyring_banner.emit("button-clicked")
    wait_for(lambda: client.service is not None)
    wait_for(lambda: not page.keyring_banner.get_revealed())
    assert page.hero.title == "Connecting…"
    assert not page.session_banner.get_revealed()


def test_window_shows_welcome_when_the_open_keyring_has_no_keys(
        window, keyring):
    wait_for(lambda: shown(window, "ready"))
    keyring.locked = False
    keyring.values.clear()
    shown(window, "ready").keyring_banner.emit("button-clicked")
    wait_for(lambda: not shown(window, "ready"))
    assert not window._client.needed


def test_sign_in_uses_the_clients_keys_and_says_session_only(
        window, client, keyring, monkeypatch):
    from reperio.setup import connect
    wait_for(lambda: shown(window, "ready"))
    window.sign_out()
    keyring.refuse_store = True

    def fake_connect(*_args, keys):
        assert keys is client.keys
        keys.save(b"n" * 32, b"q" * 32)
    monkeypatch.setattr(connect, "connect", fake_connect)
    window._push_account(True)
    page = shown(window, "account")
    page._username.set_text("alice")
    page._passphrase.set_text("pass")
    page._repeat.set_text("pass")
    page._submit()
    wait_for(lambda: shown(window, "ready"))
    assert client.service is not None
    assert shown(window, "ready").session_banner.get_revealed()


def test_delete_account_asks_to_unlock_first(window, client, monkeypatch):
    from gi.repository import Adw
    alerts = []
    monkeypatch.setattr(Adw.AlertDialog, "present",
                        lambda alert, _parent: alerts.append(alert))
    wait_for(lambda: shown(window, "ready"))
    preferences = window.show_preferences()
    preferences.delete_button.emit("clicked")
    alerts[0].emit("response", "delete")
    wait_for(lambda: len(alerts) == 2)
    assert alerts[1].get_heading() == "Account Not Deleted"
    assert "Unlock it on the main page" in alerts[1].get_body()
    assert client.locked and client.config == CONFIG
    assert preferences.get_can_close()
