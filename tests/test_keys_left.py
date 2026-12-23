"""Signing out while the keyring is locked (issue #99): the keys stay in
it, the app says so and removes them when the user asks, and no start
runs another account with them. The keyring is the fake of
test_locked_keyring.py; the real prompt, libsecret and the Secret portal
are not part of these tests."""
import json
import os

import pytest

pytest.importorskip("gi")

from private_bus import wait_for  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.fmd.keys import MASTER_KEY, PASSWORD_KEY, KeyStore  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import connect, sms_config  # noqa: E402
from reperio.setup.config import AccountConfig  # noqa: E402
from test_locked_keyring import (  # noqa: E402
    CONFIG, LockedKeyring, Service, Sleep)

OLD = (b"m" * 32, b"p" * 32)
NEW = (b"n" * 32, b"q" * 32)
BOB = AccountConfig("https://fmd.example.org", "bob")


class Rig:
    """The client of one process after another on the same files and
    keyring, which is locked from the first start on."""

    def __init__(self, folder):
        self.folder = folder
        self.store = setup_config.store(folder / "account.json")
        self.store.save(CONFIG)
        self.keyring = LockedKeyring()
        KeyStore(self.keyring).save(*OLD)
        self.start()

    def start(self):
        self.keyring.forget_memory()
        self.client = Client(
            self.store, KeyStore(self.keyring), registry=Registry(),
            state_path=self.folder / "device.json", service_cls=Service,
            home=self.folder,
            sms_store=sms_config.store(self.folder / "sms.json"),
            sleep_cls=Sleep)
        read = []
        self.client.start_saved(lambda _config: read.append(True))
        wait_for(lambda: read)

    def sign_out(self):
        done = []
        self.client.log_out(lambda: done.append(True))
        wait_for(lambda: done)

    def remove(self):
        done = []
        self.client.remove_left_keys(done.append)
        wait_for(lambda: done)
        return done[0]

    def sign_in(self):
        self.client.keys.save(*NEW)
        self.client.set_up(BOB)


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


# The keys

@pytest.mark.parametrize("portal, prompts", [(False, 0), (True, 1)])
def test_clear_says_that_keys_stay_after_one_prompt(portal, prompts):
    keyring = LockedKeyring()
    keys = KeyStore(keyring)
    keys.save(*OLD)
    keyring.portal = portal
    assert keys.clear() is False
    assert keyring.prompts == prompts
    assert set(keyring.values) == {MASTER_KEY, PASSWORD_KEY}
    keyring.locked = False
    assert keys.clear() is True
    assert keyring.values == {}


def test_refused_clear_leaves_no_key_in_memory():
    keyring = LockedKeyring()
    keys = KeyStore(keyring)
    keyring.refuse_store = True
    keys.save(*OLD)
    assert keys.clear() is False
    assert keyring.memory == {} and not keys.session_only()


@pytest.mark.parametrize("portal", [False, True])
def test_unlock_and_clear_prompts_once(portal):
    keyring = LockedKeyring()
    keys = KeyStore(keyring)
    keys.save(*OLD)
    keyring.portal = portal
    assert keys.unlock_and_clear() is False
    assert keyring.prompts == 1
    # Kept by a sign-in that was given up: must not hide the locked entry.
    keyring.memory[MASTER_KEY] = "x"
    assert keys.unlock_and_clear() is False
    assert keyring.prompts == 2
    keyring.locked = False
    assert keys.unlock_and_clear() is True
    assert keyring.values == {}


# The client

def test_sign_out_says_that_keys_are_left_also_after_a_restart(rig):
    assert rig.client.locked and not rig.client.keys_left
    rig.sign_out()
    assert rig.client.keys_left and not rig.client.needed
    prompts = rig.keyring.prompts
    rig.start()
    assert rig.client.keys_left
    assert rig.client.config is None and not rig.client.locked
    # Only the user has the keyring asked again.
    assert rig.keyring.prompts == prompts


def test_sign_out_with_an_open_keyring_leaves_nothing(rig):
    rig.keyring.locked = False
    rig.start()
    assert rig.client.service is not None
    rig.sign_out()
    assert not rig.client.keys_left and rig.keyring.values == {}
    assert rig.store.load() == AccountConfig()


def test_the_note_is_there_while_the_prompt_is_open(rig):
    """The process may end before the prompt is answered."""
    rig.keyring.portal = True
    rig.keyring.answer.clear()
    prompts = rig.keyring.prompts
    done = []
    rig.client.log_out(lambda: done.append(True))
    wait_for(lambda: rig.keyring.prompts > prompts)
    assert rig.store.load() == AccountConfig(keys_left=True)
    # A window opened meanwhile does not say so yet.
    read = []
    rig.client.start_saved(lambda _config: read.append(True))
    wait_for(lambda: read)
    assert not rig.client.keys_left
    rig.keyring.locked = False
    rig.keyring.answer.set()
    wait_for(lambda: done)
    assert not rig.client.keys_left
    assert rig.store.load() == AccountConfig()


def test_removed_when_the_user_asks(rig):
    rig.sign_out()
    assert rig.remove() is False
    assert rig.client.keys_left and rig.store.load().keys_left
    rig.keyring.locked = False
    assert rig.remove() is True
    assert rig.keyring.values == {} and not rig.client.keys_left
    rig.start()
    assert not rig.client.keys_left


def test_sign_in_that_replaces_the_keys_ends_the_note(rig):
    rig.sign_out()
    rig.keyring.locked = False
    rig.sign_in()
    assert rig.store.load() == BOB and not rig.client.keys_left
    rig.start()
    assert rig.client.config == BOB
    assert (rig.client.keys.master_key(),
            rig.client.keys.password_key()) == NEW


@pytest.mark.parametrize("noted", [True, False])
def test_no_start_runs_a_new_account_with_the_old_keys(rig, noted):
    """`noted` False: left by a version that kept no note."""
    rig.sign_out()
    if not noted:
        rig.store.save(AccountConfig())
        rig.start()
    rig.keyring.refuse_store = True
    rig.sign_in()
    assert rig.client.session_only and not rig.client.keys_left
    rig.keyring.locked = False      # as after the next login
    rig.start()
    assert rig.client.service is None and rig.client.config is None
    assert rig.client.keys_left == noted
    assert KeyStore(rig.keyring).master_key() == OLD[0]


def test_sign_out_of_keys_the_keyring_never_took_leaves_none(rig):
    """As without a keyring service, where Remove could never succeed."""
    rig.keyring.values.clear()
    rig.store.save(AccountConfig())
    rig.start()
    rig.keyring.refuse_store = rig.keyring.portal = True
    rig.sign_in()
    rig.sign_out()
    assert not rig.client.keys_left
    assert rig.store.load() == AccountConfig()


def test_one_key_taken_is_noted(rig):
    """The prompt for the first key dismissed, that for the second not."""
    rig.keyring.values.clear()
    rig.store.save(AccountConfig())
    rig.start()
    rig.keyring.refuse_store = True
    rig.client.keys.save(*NEW)
    rig.keyring.refuse_store = False
    rig.client.keys.save_password_key(NEW[1])
    rig.client.set_up(BOB)
    assert rig.client.session_only
    rig.start()
    assert rig.client.config is None and rig.client.keys_left
    rig.keyring.locked = False
    assert rig.remove() is True and rig.keyring.values == {}


def test_sign_in_waits_for_the_removal(rig, monkeypatch):
    """Otherwise it could take the new keys."""
    import threading
    rig.sign_out()
    rig.keyring.answer.clear()
    prompts, removed = rig.keyring.prompts, []
    rig.client.remove_left_keys(removed.append)
    wait_for(lambda: rig.keyring.prompts > prompts)
    monkeypatch.setattr(connect, "connect",
                        lambda *_args, keys: keys.save(*NEW))
    signing_in = threading.Thread(
        target=rig.client.sign_in, args=(threading.Event(),))
    signing_in.start()
    signing_in.join(0.5)
    assert signing_in.is_alive()
    rig.keyring.locked = False
    rig.keyring.answer.set()
    signing_in.join(10)
    wait_for(lambda: removed)
    assert (rig.client.keys.master_key(),
            rig.client.keys.password_key()) == NEW


def test_account_file_of_an_earlier_version(rig):
    (rig.folder / "account.json").write_text(json.dumps(
        {"version": 1, "account": {"server": CONFIG.server,
                                   "username": CONFIG.username}}))
    rig.keyring.locked = False
    rig.start()
    assert rig.client.service is not None and rig.client.config == CONFIG
    assert not rig.client.keys_left


# The window

@pytest.fixture
def window(rig):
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
    win = Window(None, client=rig.client)
    wait_for(lambda: win._nav.get_visible_page().get_tag() == "ready")
    yield win
    win.destroy()


def banner(window):
    """The one about the keys on the page shown."""
    from gi.repository import Adw
    from reperio.ui.keys_left import KEYS_LEFT

    def search(widget):
        if isinstance(widget, Adw.Banner) and widget.get_title() == KEYS_LEFT:
            return widget
        child = widget.get_first_child()
        while child is not None:
            found = search(child)
            if found is not None:
                return found
            child = child.get_next_sibling()
        return None
    return search(window._nav.get_visible_page())


@pytest.mark.parametrize("by_sms, tag", [(False, "welcome"),
                                         (True, "ready")])
def test_banner_says_so_and_removes(rig, window, by_sms, tag):
    from reperio.ui.keys_left import REMOVED, STILL_LOCKED
    assert banner(window) is None       # with an account
    if by_sms:
        rig.client._sms._config = sms_config.SmsConfig(True, ["+491711234567"])
    toasts = []
    window._toast = lambda _page, text: toasts.append(text)
    window.sign_out()
    page = window._nav.get_visible_page()
    assert page.get_tag() == tag
    wait_for(lambda: banner(window).get_revealed())

    banner(window).emit("button-clicked")
    assert not banner(window).get_sensitive()
    wait_for(lambda: toasts)
    assert toasts == [STILL_LOCKED]
    assert banner(window).get_sensitive() and banner(window).get_revealed()

    rig.keyring.locked = False
    banner(window).emit("button-clicked")
    wait_for(lambda: len(toasts) == 2)
    assert toasts[1] == REMOVED
    wait_for(lambda: not banner(window).get_revealed())
    assert rig.keyring.values == {}
